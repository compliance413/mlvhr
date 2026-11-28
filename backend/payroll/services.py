import csv
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO, StringIO
from uuid import uuid4

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from rest_framework.exceptions import ValidationError

from organization.models import Employee
from leave.models import EmployeeLeaveAssignment, LeaveRequest
from leave.services import leave_days
from .models import (
    BankTransferExport, EmployeeCompensation, EmployeeTaxDeclaration,
    PayrollAdjustment, PayrollLine, PayrollLineItem, PayrollPeriod,
    PayrollRun, Payslip, StatutoryRuleSet,
)

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def money(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def active_compensation(employee, period):
    return EmployeeCompensation.objects.filter(
        tenant=employee.tenant,
        employee=employee,
        effective_from__lte=period.end_date,
    ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=period.end_date)).select_related("structure").prefetch_related("structure__components__component", "structure__components__based_on").first()


def statutory_amounts(configuration, gross, taxable_gross, component_amounts):
    basis_name = configuration.get("basis", "gross")
    if basis_name == "taxable_gross":
        basis = taxable_gross
    elif basis_name == "taxable_after_declarations":
        basis = max(ZERO, taxable_gross - component_amounts.get("DECLARATION_TOTAL", ZERO))
    elif basis_name == "component_codes":
        codes = configuration.get("component_codes", [])
        basis = sum((component_amounts.get(code, ZERO) for code in codes), ZERO)
    else:
        basis = gross
    maximum_wage = configuration.get("maximum_wage")
    minimum_wage = configuration.get("minimum_wage")
    if maximum_wage is not None and basis > Decimal(str(maximum_wage)):
        return ZERO, ZERO, basis
    if minimum_wage is not None and basis < Decimal(str(minimum_wage)):
        return ZERO, ZERO, basis
    ceiling = configuration.get("wage_ceiling")
    if ceiling is not None:
        basis = min(basis, Decimal(str(ceiling)))

    def calculate(prefix):
        fixed = Decimal(str(configuration.get(f"fixed_{prefix}", "0")))
        rate = Decimal(str(configuration.get(f"{prefix}_rate_percent", "0")))
        value = fixed + (basis * rate / Decimal(100))
        cap = configuration.get(f"{prefix}_cap")
        if cap is not None:
            value = min(value, Decimal(str(cap)))
        return money(value)

    return calculate("employee"), calculate("employer"), basis


def financial_year_for(day):
    start_year = day.year if day.month >= 4 else day.year - 1
    return f"{start_year}-{(start_year + 1) % 100:02d}"


def sum_declared_amounts(value):
    if isinstance(value, dict):
        return sum((sum_declared_amounts(item) for item in value.values()), ZERO)
    if isinstance(value, list):
        return sum((sum_declared_amounts(item) for item in value), ZERO)
    if isinstance(value, (int, float, Decimal)) or (isinstance(value, str) and value.strip()):
        try:
            return Decimal(str(value))
        except Exception:
            return ZERO
    return ZERO


def unpaid_leave_days(employee, period):
    assignment = EmployeeLeaveAssignment.objects.filter(
        tenant=employee.tenant, employee=employee, effective_from__lte=period.start_date,
    ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=period.end_date)).select_related("policy").first()
    if not assignment:
        return Decimal("0"), Decimal("0")
    total_workdays = leave_days(employee, assignment.policy, period.start_date, period.end_date)
    if total_workdays <= 0:
        return Decimal("0"), Decimal("0")
    unpaid = Decimal("0")
    requests = LeaveRequest.objects.filter(
        tenant=employee.tenant,
        employee=employee,
        status=LeaveRequest.Status.APPROVED,
        leave_type__paid=False,
        start_date__lte=period.end_date,
        end_date__gte=period.start_date,
    )
    for leave_request in requests:
        start = max(leave_request.start_date, period.start_date)
        end = min(leave_request.end_date, period.end_date)
        unpaid += leave_days(employee, assignment.policy, start, end)
    return min(unpaid, total_workdays), total_workdays


@transaction.atomic
def calculate_payroll_run(run, actor):
    if run.status != PayrollRun.Status.DRAFT:
        raise ValidationError({"detail": "Only a draft payroll run can be calculated."})
    period = run.period
    employees = Employee.objects.filter(tenant=run.tenant, status=Employee.Status.ACTIVE).select_related("location", "department").order_by("employee_number")
    compensations = {comp.employee_id: comp for comp in EmployeeCompensation.objects.filter(
        tenant=run.tenant,
        employee__in=employees,
        effective_from__lte=period.end_date,
    ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=period.end_date)).select_related("structure").prefetch_related("structure__components__component", "structure__components__based_on")}
    missing = [employee.employee_number for employee in employees if employee.id not in compensations]
    if missing:
        raise ValidationError({"employees_without_compensation": missing})

    rule_sets = list(StatutoryRuleSet.objects.filter(
        tenant=run.tenant,
        active=True,
        effective_from__lte=period.end_date,
    ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=period.start_date)).order_by("rule_type", "jurisdiction", "-version"))
    # Only the highest active version for a rule/jurisdiction applies to a run.
    effective_rules = {}
    for rule in rule_sets:
        effective_rules.setdefault((rule.jurisdiction, rule.rule_type), rule)

    snapshots = []
    for rule in effective_rules.values():
        snapshots.append({
            "jurisdiction": rule.jurisdiction,
            "rule_type": rule.rule_type,
            "version": rule.version,
            "effective_from": rule.effective_from.isoformat(),
            "configuration": rule.configuration,
        })

    for employee in employees:
        compensation = compensations[employee.id]
        values = {}
        items = []
        gross = ZERO
        deductions = ZERO
        taxable_gross = ZERO
        contributions = ZERO
        component_amounts = {}
        structure_components = compensation.structure.components.select_related("component", "based_on").order_by("sort_order", "component__code")
        for entry in structure_components:
            if entry.calculation_method == "percentage":
                if not entry.based_on or entry.based_on.code not in values:
                    raise ValidationError({"detail": f"Salary structure {compensation.structure.name} has a percentage component whose basis is not earlier in order."})
                amount = money(values[entry.based_on.code] * entry.amount / Decimal(100))
            else:
                amount = money(entry.amount)
            component = entry.component
            values[component.code] = amount
            component_amounts[component.code] = amount
            if component.component_type == "earning":
                gross += amount
                if component.taxable:
                    taxable_gross += amount
                item_type = PayrollLineItem.ItemType.EARNING
            else:
                deductions += amount
                item_type = PayrollLineItem.ItemType.DEDUCTION
            if amount:
                items.append({"code": component.code, "name": component.name, "item_type": item_type, "amount": amount, "taxable": component.taxable})

        unpaid_days, workdays = unpaid_leave_days(employee, period)
        if unpaid_days and workdays:
            lop_amount = money(gross * unpaid_days / workdays)
            paid_ratio = max(ZERO, (workdays - unpaid_days) / workdays)
            deductions += lop_amount
            taxable_gross = money(taxable_gross * paid_ratio)
            items.append({"code": "LOP", "name": f"Unpaid leave ({unpaid_days} day(s))", "item_type": PayrollLineItem.ItemType.DEDUCTION, "amount": lop_amount, "taxable": False})

        start_year = period.end_date.year if period.end_date.month >= 4 else period.end_date.year - 1
        financial_year = f"{start_year}-{(start_year + 1) % 100:02d}"
        declaration = EmployeeTaxDeclaration.objects.filter(
            tenant=run.tenant, employee=employee, financial_year=financial_year,
            status=EmployeeTaxDeclaration.Status.APPROVED,
        ).first()
        declaration_total = sum_declared_amounts(declaration.declarations) if declaration else ZERO
        component_amounts["DECLARATION_TOTAL"] = declaration_total
        declaration_regime = declaration.regime if declaration else "new"

        employee_state = employee.location.state.strip().upper() if employee.location and employee.location.state else ""
        applicable_rules = [rule for rule in effective_rules.values() if rule.jurisdiction.strip().upper() in {"IN", "INDIA", employee_state}]
        for rule in applicable_rules:
            configurations_by_regime = rule.configuration.get("regimes", {})
            rule_configuration = configurations_by_regime.get(declaration_regime, rule.configuration)
            employee_amount, employer_amount, basis = statutory_amounts(rule_configuration, gross, taxable_gross, component_amounts)
            if employee_amount:
                deductions += employee_amount
                items.append({"code": f"STAT_{rule.rule_type}_EE", "name": f"{rule.rule_type} (employee)", "item_type": PayrollLineItem.ItemType.DEDUCTION, "amount": employee_amount, "taxable": False})
            if employer_amount:
                contributions += employer_amount
                items.append({"code": f"STAT_{rule.rule_type}_ER", "name": f"{rule.rule_type} (employer)", "item_type": PayrollLineItem.ItemType.EMPLOYER, "amount": employer_amount, "taxable": False})
            component_amounts[f"STAT_{rule.rule_type}_BASIS"] = basis

        approved_adjustments = PayrollAdjustment.objects.filter(
            tenant=run.tenant,
            period=period,
            employee=employee,
            status=PayrollAdjustment.Status.APPROVED,
            applied_run__isnull=True,
        )
        for adjustment in approved_adjustments:
            item_type = PayrollLineItem.ItemType.EARNING if adjustment.adjustment_type == PayrollAdjustment.AdjustmentType.EARNING else PayrollLineItem.ItemType.DEDUCTION
            amount = money(adjustment.amount)
            if item_type == PayrollLineItem.ItemType.EARNING:
                gross += amount
            else:
                deductions += amount
            items.append({"code": "ARREAR_EARNING" if item_type == "earning" else "ARREAR_DEDUCTION", "name": adjustment.description, "item_type": item_type, "amount": amount, "taxable": item_type == "earning"})

        net = money(gross - deductions)
        if net < ZERO:
            raise ValidationError({"detail": f"Calculated net pay is negative for employee {employee.employee_number}."})
        line = PayrollLine.objects.create(
            tenant=run.tenant,
            run=run,
            employee=employee,
            gross_pay=money(gross),
            total_deductions=money(deductions),
            employer_contributions=money(contributions),
            net_pay=net,
            calculation_snapshot={
                "structure_id": str(compensation.structure_id),
                "structure_name": compensation.structure.name,
                "period_start": period.start_date.isoformat(),
                "period_end": period.end_date.isoformat(),
                "component_amounts": {code: str(amount) for code, amount in component_amounts.items()},
                "annual_ctc": str(compensation.annual_ctc),
                "financial_year": financial_year,
                "approved_declarations_total": str(declaration_total),
                "unpaid_leave_days": str(unpaid_days),
            },
        )
        PayrollLineItem.objects.bulk_create([
            PayrollLineItem(tenant=run.tenant, payroll_line=line, **item) for item in items
        ])
        approved_adjustments.update(status=PayrollAdjustment.Status.APPLIED, applied_run=run)

    run.rule_snapshots = snapshots
    run.status = PayrollRun.Status.CALCULATED
    run.save(update_fields=["rule_snapshots", "status", "updated_at"])
    period.status = PayrollPeriod.Status.PROCESSED
    period.save(update_fields=["status", "updated_at"])
    return run


def payslip_pdf(line):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=18 * mm, leftMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm)
    styles = getSampleStyleSheet()
    period = line.run.period
    employee = line.employee
    content = [
        Paragraph("MLVHR Payslip", styles["Title"]),
        Paragraph(f"{period.name} · Payment date {period.payment_date:%d %b %Y}", styles["Normal"]),
        Spacer(1, 8 * mm),
        Paragraph(f"Employee: {employee.legal_name} ({employee.employee_number})", styles["Normal"]),
        Paragraph(f"Department: {employee.department.name if employee.department else '—'}", styles["Normal"]),
        Spacer(1, 5 * mm),
    ]
    rows = [["Code", "Description", "Type", "Amount"]]
    for item in line.items.all():
        rows.append([item.code, item.name, item.get_item_type_display(), f"{line.run.period.tenant.currency} {item.amount:,.2f}"])
    rows.extend([
        ["", "Gross pay", "", f"{period.tenant.currency} {line.gross_pay:,.2f}"],
        ["", "Deductions", "", f"{period.tenant.currency} {line.total_deductions:,.2f}"],
        ["", "Net pay", "", f"{period.tenant.currency} {line.net_pay:,.2f}"],
    ])
    table = Table(rows, colWidths=[28 * mm, 78 * mm, 36 * mm, 38 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#172442")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d8deea")),
        ("ALIGN", (-1, 1), (-1, -1), "RIGHT"),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#eaf7f1")),
        ("FONTNAME", (0, -3), (-1, -1), "Helvetica-Bold"),
        ("PADDING", (0, 0), (-1, -1), 7),
    ]))
    content.append(table)
    content.append(Spacer(1, 7 * mm))
    content.append(Paragraph("This is a system-generated payslip.", styles["Italic"]))
    doc.build(content)
    return buffer.getvalue()


@transaction.atomic
def complete_payroll_run(run):
    if run.status != PayrollRun.Status.CALCULATED:
        raise ValidationError({"detail": "Calculate the payroll run before completing it."})
    for line in run.lines.select_related("employee", "run__period").prefetch_related("items"):
        pdf_content = payslip_pdf(line)
        storage_key = default_storage.save(
            f"mlvhr/{run.tenant_id}/payslips/{line.id}/{uuid4().hex}.pdf",
            ContentFile(pdf_content),
        )
        Payslip.objects.get_or_create(
            tenant=run.tenant,
            payroll_line=line,
            defaults={"storage_key": storage_key, "generated_at": timezone.now()},
        )
    run.status = PayrollRun.Status.COMPLETED
    run.completed_at = timezone.now()
    run.save(update_fields=["status", "completed_at", "updated_at"])
    run.period.status = PayrollPeriod.Status.COMPLETED
    run.period.save(update_fields=["status", "updated_at"])
    return run


def generate_bank_export(run, actor):
    if run.status != PayrollRun.Status.COMPLETED:
        raise ValidationError({"detail": "Complete the payroll run before creating a bank transfer file."})
    lines = run.lines.select_related("employee").order_by("employee__employee_number")
    missing = [line.employee.employee_number for line in lines if not hasattr(line.employee, "bank_account") or line.employee.bank_account.status != "verified"]
    if missing:
        raise ValidationError({"employees_without_verified_bank_accounts": missing})
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Employee Number", "Account Holder", "Bank Name", "Account Number", "IFSC", "Amount", "Narration"])
    for line in lines:
        account = line.employee.bank_account
        writer.writerow([
            line.employee.employee_number,
            account.account_holder,
            account.bank_name,
            account.account_number,
            account.ifsc_code,
            f"{line.net_pay:.2f}",
            f"Salary {run.period.name}",
        ])
    storage_key = default_storage.save(
        f"mlvhr/{run.tenant_id}/bank-exports/{run.id}/{uuid4().hex}.csv",
        ContentFile(output.getvalue().encode("utf-8-sig")),
    )
    return BankTransferExport.objects.create(
        tenant=run.tenant, run=run, format="csv", storage_key=storage_key, generated_at=timezone.now(),
    )
