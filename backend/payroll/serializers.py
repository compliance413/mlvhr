from datetime import timedelta
from decimal import Decimal
import re

from rest_framework import serializers

from organization.models import Employee
from .models import (
    BankTransferExport, EmployeeBankAccount, EmployeeCompensation, EmployeeTaxDeclaration,
    PayrollAdjustment, PayrollLine, PayrollLineItem, PayrollPeriod, PayrollRun,
    Payslip, SalaryComponent, SalaryStructure, SalaryStructureComponent, StatutoryRuleSet,
)


class SalaryComponentSerializer(serializers.ModelSerializer):
    class Meta:
        model = SalaryComponent
        fields = ["id", "code", "name", "component_type", "taxable", "active", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_code(self, value):
        return value.strip().upper()


class SalaryStructureSerializer(serializers.ModelSerializer):
    component_count = serializers.IntegerField(source="components.count", read_only=True)

    class Meta:
        model = SalaryStructure
        fields = ["id", "name", "currency", "effective_from", "effective_to", "active", "component_count", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        start = attrs.get("effective_from", getattr(self.instance, "effective_from", None))
        end = attrs.get("effective_to", getattr(self.instance, "effective_to", None))
        if start and end and end < start:
            raise serializers.ValidationError({"effective_to": "The end date must be on or after the start date."})
        return attrs


class SalaryStructureComponentSerializer(serializers.ModelSerializer):
    component_name = serializers.CharField(source="component.name", read_only=True)
    component_code = serializers.CharField(source="component.code", read_only=True)
    based_on_code = serializers.CharField(source="based_on.code", read_only=True, default="")

    class Meta:
        model = SalaryStructureComponent
        fields = ["id", "structure", "component", "component_name", "component_code", "amount", "calculation_method", "based_on", "based_on_code", "sort_order"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        tenant = self.context["request"].tenant
        structure = attrs.get("structure", getattr(self.instance, "structure", None))
        component = attrs.get("component", getattr(self.instance, "component", None))
        based_on = attrs.get("based_on", getattr(self.instance, "based_on", None))
        method = attrs.get("calculation_method", getattr(self.instance, "calculation_method", "fixed"))
        if structure and structure.tenant_id != tenant.id:
            raise serializers.ValidationError({"structure": "Choose a salary structure in the selected company."})
        if structure and not structure.active:
            raise serializers.ValidationError({"structure": "Choose an active salary structure."})
        if component and component.tenant_id != tenant.id:
            raise serializers.ValidationError({"component": "Choose a component in the selected company."})
        if based_on and based_on.tenant_id != tenant.id:
            raise serializers.ValidationError({"based_on": "Choose a component in the selected company."})
        if method == SalaryStructureComponent.CalculationMethod.PERCENTAGE:
            if not based_on:
                raise serializers.ValidationError({"based_on": "Choose the salary component used as the percentage basis."})
            if based_on.component_type != SalaryComponent.ComponentType.EARNING:
                raise serializers.ValidationError({"based_on": "Percentage basis must be an earning component."})
            if structure and not structure.components.filter(component=based_on).exists():
                raise serializers.ValidationError({"based_on": "Add the basis component to this structure first."})
            if component and component.pk == based_on.pk:
                raise serializers.ValidationError({"based_on": "A component cannot be based on itself."})
        if attrs.get("amount", Decimal("0")) < 0:
            raise serializers.ValidationError({"amount": "Salary component values cannot be negative."})
        return attrs


class EmployeeCompensationSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    employee_number = serializers.CharField(source="employee.employee_number", read_only=True)
    structure_name = serializers.CharField(source="structure.name", read_only=True)

    class Meta:
        model = EmployeeCompensation
        fields = ["id", "employee", "employee_name", "employee_number", "structure", "structure_name", "effective_from", "effective_to", "annual_ctc", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        tenant = self.context["request"].tenant
        employee = attrs.get("employee", getattr(self.instance, "employee", None))
        structure = attrs.get("structure", getattr(self.instance, "structure", None))
        start = attrs.get("effective_from", getattr(self.instance, "effective_from", None))
        end = attrs.get("effective_to", getattr(self.instance, "effective_to", None))
        if employee and employee.tenant_id != tenant.id:
            raise serializers.ValidationError({"employee": "Choose an employee in the selected company."})
        if structure and structure.tenant_id != tenant.id:
            raise serializers.ValidationError({"structure": "Choose a salary structure in the selected company."})
        if start and end and end < start:
            raise serializers.ValidationError({"effective_to": "The end date must be on or after the start date."})
        if employee and start:
            conflicts = EmployeeCompensation.objects.filter(tenant=tenant, employee=employee)
            if self.instance:
                conflicts = conflicts.exclude(pk=self.instance.pk)
            if end:
                conflicts = conflicts.filter(effective_from__lte=end)
            from django.db.models import Q
            conflicts = conflicts.filter(Q(effective_to__isnull=True) | Q(effective_to__gte=start))
            if conflicts.exists():
                raise serializers.ValidationError("This employee already has compensation covering overlapping dates.")
        if attrs.get("annual_ctc", Decimal("0")) < 0:
            raise serializers.ValidationError({"annual_ctc": "Annual CTC cannot be negative."})
        return attrs


class StatutoryRuleSetSerializer(serializers.ModelSerializer):
    class Meta:
        model = StatutoryRuleSet
        fields = ["id", "jurisdiction", "rule_type", "version", "effective_from", "effective_to", "configuration", "active", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        config = attrs.get("configuration", getattr(self.instance, "configuration", {}))
        if not isinstance(config, dict):
            raise serializers.ValidationError({"configuration": "Provide a JSON object."})
        for key in ("employee_rate_percent", "employer_rate_percent"):
            value = config.get(key)
            if value is not None:
                try:
                    rate = Decimal(str(value))
                except Exception as exc:
                    raise serializers.ValidationError({"configuration": f"{key} must be numeric."}) from exc
                if rate < 0 or rate > 100:
                    raise serializers.ValidationError({"configuration": f"{key} must be between 0 and 100."})
        return attrs


class EmployeeTaxDeclarationSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)

    class Meta:
        model = EmployeeTaxDeclaration
        fields = ["id", "employee", "employee_name", "financial_year", "regime", "declarations", "status", "submitted_at", "reviewed_by", "reviewed_at", "created_at"]
        read_only_fields = ["id", "employee", "status", "submitted_at", "reviewed_by", "reviewed_at", "created_at"]

    def validate(self, attrs):
        if not self.context["request"].employee_profile_id:
            raise serializers.ValidationError("Your MLVHR login is not linked to an employee profile.")
        year = attrs.get("financial_year", getattr(self.instance, "financial_year", ""))
        if len(year) != 7 or year[4] != "-" or not year[:4].isdigit() or not year[5:].isdigit():
            raise serializers.ValidationError({"financial_year": "Use a year label such as 2026-27."})
        if not isinstance(attrs.get("declarations", getattr(self.instance, "declarations", {})), dict):
            raise serializers.ValidationError({"declarations": "Provide a JSON object of declaration amounts."})
        if self.instance and self.instance.status != EmployeeTaxDeclaration.Status.DRAFT:
            raise serializers.ValidationError("Only draft declarations can be edited.")
        return attrs


class PayrollPeriodSerializer(serializers.ModelSerializer):
    class Meta:
        model = PayrollPeriod
        fields = ["id", "name", "start_date", "end_date", "payment_date", "status", "created_at"]
        read_only_fields = ["id", "status", "created_at"]

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        pay = attrs.get("payment_date", getattr(self.instance, "payment_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "The period end must be on or after the start date."})
        if start and end and pay and not start <= pay <= end + timedelta(days=45):
            raise serializers.ValidationError({"payment_date": "Payment date must be during the period or within 45 days after it."})
        if self.instance and self.instance.runs.filter(status__in=[PayrollRun.Status.CALCULATED, PayrollRun.Status.COMPLETED]).exists():
            raise serializers.ValidationError("A period with a calculated payroll run cannot be edited.")
        return attrs


class PayrollRunSerializer(serializers.ModelSerializer):
    period_name = serializers.CharField(source="period.name", read_only=True)
    employee_count = serializers.IntegerField(source="lines.count", read_only=True)
    total_net_pay = serializers.SerializerMethodField()

    class Meta:
        model = PayrollRun
        fields = ["id", "period", "period_name", "run_number", "status", "employee_count", "total_net_pay", "completed_at", "created_at"]
        read_only_fields = ["id", "run_number", "status", "completed_at", "created_at"]

    def get_total_net_pay(self, run):
        return sum((line.net_pay for line in run.lines.all()), Decimal("0.00"))

    def validate_period(self, value):
        if value.tenant_id != self.context["request"].tenant.id:
            raise serializers.ValidationError("Choose a payroll period in the selected company.")
        return value


class PayrollLineItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = PayrollLineItem
        fields = ["id", "code", "name", "item_type", "amount", "taxable"]


class PayrollLineSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    employee_number = serializers.CharField(source="employee.employee_number", read_only=True)
    items = PayrollLineItemSerializer(many=True, read_only=True)

    class Meta:
        model = PayrollLine
        fields = ["id", "employee", "employee_name", "employee_number", "gross_pay", "total_deductions", "employer_contributions", "net_pay", "items"]


class PayrollAdjustmentSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    period_name = serializers.CharField(source="period.name", read_only=True)

    class Meta:
        model = PayrollAdjustment
        fields = ["id", "period", "period_name", "employee", "employee_name", "adjustment_type", "amount", "description", "status", "approved_by", "applied_run", "created_at"]
        read_only_fields = ["id", "status", "approved_by", "applied_run", "created_at"]

    def validate(self, attrs):
        tenant = self.context["request"].tenant
        period = attrs.get("period")
        employee = attrs.get("employee")
        if period.tenant_id != tenant.id or employee.tenant_id != tenant.id:
            raise serializers.ValidationError("Select a period and employee in the selected company.")
        if attrs.get("amount", Decimal("0")) <= 0:
            raise serializers.ValidationError({"amount": "Arrear amount must be greater than zero."})
        return attrs


class BankAccountSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    masked_account = serializers.SerializerMethodField()
    account_number = serializers.CharField(write_only=True, required=False)
    ifsc_code = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = EmployeeBankAccount
        fields = ["id", "employee", "employee_name", "bank_name", "account_holder", "account_number", "masked_account", "ifsc_code", "account_type", "status", "created_at"]
        read_only_fields = ["id", "status", "created_at"]

    def get_masked_account(self, account):
        return f"****{account.account_number[-4:]}" if account.account_number else ""

    def validate_employee(self, value):
        if value.tenant_id != self.context["request"].tenant.id:
            raise serializers.ValidationError("Choose an employee in the selected company.")
        return value

    def validate(self, attrs):
        if self.instance is None:
            if not attrs.get("account_number") or not attrs.get("ifsc_code"):
                raise serializers.ValidationError({"account_number": "Account number and IFSC are required."})
        account_number = attrs.get("account_number")
        if account_number is not None:
            account_number = "".join(account_number.split())
            if not account_number.isdigit() or not 8 <= len(account_number) <= 18:
                raise serializers.ValidationError({"account_number": "Enter an 8 to 18 digit bank account number."})
            attrs["account_number"] = account_number
        ifsc_code = attrs.get("ifsc_code")
        if ifsc_code is not None:
            ifsc_code = ifsc_code.strip().upper()
            if not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", ifsc_code):
                raise serializers.ValidationError({"ifsc_code": "Enter a valid 11 character Indian IFSC code."})
            attrs["ifsc_code"] = ifsc_code
        return attrs


class PayslipSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="payroll_line.employee.legal_name", read_only=True)
    employee_id = serializers.UUIDField(source="payroll_line.employee_id", read_only=True)
    employee_number = serializers.CharField(source="payroll_line.employee.employee_number", read_only=True)
    period_name = serializers.CharField(source="payroll_line.run.period.name", read_only=True)
    net_pay = serializers.DecimalField(source="payroll_line.net_pay", max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = Payslip
        fields = ["id", "employee_id", "employee_name", "employee_number", "period_name", "net_pay", "generated_at"]


class BankTransferExportSerializer(serializers.ModelSerializer):
    period_name = serializers.CharField(source="run.period.name", read_only=True)

    class Meta:
        model = BankTransferExport
        fields = ["id", "run", "period_name", "format", "generated_at"]
        read_only_fields = ["id", "format", "generated_at"]
