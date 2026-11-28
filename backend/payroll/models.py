import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models

from organization.fields import EncryptedTextField


class TenantRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey("tenants.Tenant", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class SalaryComponent(TenantRecord):
    class ComponentType(models.TextChoices):
        EARNING = "earning", "Earning"
        DEDUCTION = "deduction", "Deduction"

    code = models.CharField(max_length=30)
    name = models.CharField(max_length=100)
    component_type = models.CharField(max_length=12, choices=ComponentType.choices)
    taxable = models.BooleanField(default=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["component_type", "name"]
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="payroll_component_tenant_code_uniq")]

    def __str__(self):
        return f"{self.name} ({self.code})"


class SalaryStructure(TenantRecord):
    name = models.CharField(max_length=120)
    currency = models.CharField(max_length=3, default="INR")
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class SalaryStructureComponent(TenantRecord):
    class CalculationMethod(models.TextChoices):
        FIXED = "fixed", "Fixed monthly amount"
        PERCENTAGE = "percentage", "Percentage of another component"

    structure = models.ForeignKey(SalaryStructure, on_delete=models.CASCADE, related_name="components")
    component = models.ForeignKey(SalaryComponent, on_delete=models.PROTECT, related_name="structure_entries")
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    calculation_method = models.CharField(max_length=12, choices=CalculationMethod.choices, default=CalculationMethod.FIXED)
    based_on = models.ForeignKey(SalaryComponent, null=True, blank=True, on_delete=models.PROTECT, related_name="percentage_entries")
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "component__code"]
        constraints = [models.UniqueConstraint(fields=["structure", "component"], name="payroll_structure_component_uniq")]


class EmployeeCompensation(TenantRecord):
    employee = models.ForeignKey("organization.Employee", on_delete=models.CASCADE, related_name="compensation_history")
    structure = models.ForeignKey(SalaryStructure, on_delete=models.PROTECT, related_name="employee_compensations")
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    annual_ctc = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))

    class Meta:
        ordering = ["-effective_from"]
        indexes = [models.Index(fields=["tenant", "employee", "effective_from"])]


class EmployeeBankAccount(TenantRecord):
    class Status(models.TextChoices):
        UNVERIFIED = "unverified", "Unverified"
        VERIFIED = "verified", "Verified"

    employee = models.OneToOneField("organization.Employee", on_delete=models.CASCADE, related_name="bank_account")
    bank_name = models.CharField(max_length=120, blank=True)
    account_holder = models.CharField(max_length=160)
    account_number = EncryptedTextField()
    ifsc_code = EncryptedTextField()
    account_type = models.CharField(max_length=20, default="savings")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.UNVERIFIED)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="bank_accounts_updated")


class StatutoryRuleSet(TenantRecord):
    jurisdiction = models.CharField(max_length=80, default="IN")
    rule_type = models.CharField(max_length=30)
    version = models.PositiveSmallIntegerField(default=1)
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    configuration = models.JSONField(default=dict)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["rule_type", "jurisdiction", "-version"]
        constraints = [models.UniqueConstraint(fields=["tenant", "jurisdiction", "rule_type", "version"], name="payroll_rule_version_uniq")]


class EmployeeTaxDeclaration(TenantRecord):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    employee = models.ForeignKey("organization.Employee", on_delete=models.CASCADE, related_name="tax_declarations")
    financial_year = models.CharField(max_length=7)
    regime = models.CharField(max_length=12, choices=[("old", "Old regime"), ("new", "New regime")], default="new")
    declarations = models.JSONField(default=dict)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="tax_declarations_reviewed")
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-financial_year"]
        constraints = [models.UniqueConstraint(fields=["tenant", "employee", "financial_year"], name="payroll_tax_declaration_year_uniq")]


class PayrollPeriod(TenantRecord):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        PROCESSED = "processed", "Processed"
        COMPLETED = "completed", "Completed"

    name = models.CharField(max_length=80)
    start_date = models.DateField()
    end_date = models.DateField()
    payment_date = models.DateField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)

    class Meta:
        ordering = ["-start_date"]
        constraints = [models.UniqueConstraint(fields=["tenant", "start_date", "end_date"], name="payroll_period_tenant_dates_uniq")]


class PayrollRun(TenantRecord):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        CALCULATED = "calculated", "Calculated"
        COMPLETED = "completed", "Completed"

    period = models.ForeignKey(PayrollPeriod, on_delete=models.PROTECT, related_name="runs")
    run_number = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="payroll_runs_started")
    completed_at = models.DateTimeField(null=True, blank=True)
    rule_snapshots = models.JSONField(default=list)

    class Meta:
        ordering = ["-run_number"]
        constraints = [models.UniqueConstraint(fields=["period", "run_number"], name="payroll_run_period_number_uniq")]


class PayrollLine(TenantRecord):
    run = models.ForeignKey(PayrollRun, on_delete=models.CASCADE, related_name="lines")
    employee = models.ForeignKey("organization.Employee", on_delete=models.PROTECT, related_name="payroll_lines")
    gross_pay = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_deductions = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    employer_contributions = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    net_pay = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    calculation_snapshot = models.JSONField(default=dict)

    class Meta:
        ordering = ["employee__legal_name"]
        constraints = [models.UniqueConstraint(fields=["run", "employee"], name="payroll_line_run_employee_uniq")]


class PayrollLineItem(TenantRecord):
    class ItemType(models.TextChoices):
        EARNING = "earning", "Earning"
        DEDUCTION = "deduction", "Deduction"
        EMPLOYER = "employer", "Employer contribution"

    payroll_line = models.ForeignKey(PayrollLine, on_delete=models.CASCADE, related_name="items")
    code = models.CharField(max_length=40)
    name = models.CharField(max_length=120)
    item_type = models.CharField(max_length=12, choices=ItemType.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    taxable = models.BooleanField(default=False)

    class Meta:
        ordering = ["item_type", "code"]


class PayrollAdjustment(TenantRecord):
    class AdjustmentType(models.TextChoices):
        EARNING = "earning", "Earning arrear"
        DEDUCTION = "deduction", "Deduction arrear"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        APPLIED = "applied", "Applied"
        REJECTED = "rejected", "Rejected"

    period = models.ForeignKey(PayrollPeriod, on_delete=models.CASCADE, related_name="adjustments")
    employee = models.ForeignKey("organization.Employee", on_delete=models.CASCADE, related_name="payroll_adjustments")
    adjustment_type = models.CharField(max_length=12, choices=AdjustmentType.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    description = models.CharField(max_length=300)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="payroll_adjustments_approved")
    applied_run = models.ForeignKey(PayrollRun, null=True, blank=True, on_delete=models.SET_NULL, related_name="adjustments_applied")

    class Meta:
        ordering = ["employee__legal_name", "created_at"]


class Payslip(TenantRecord):
    payroll_line = models.OneToOneField(PayrollLine, on_delete=models.CASCADE, related_name="payslip")
    storage_key = models.CharField(max_length=500)
    generated_at = models.DateTimeField()


class BankTransferExport(TenantRecord):
    run = models.ForeignKey(PayrollRun, on_delete=models.CASCADE, related_name="bank_exports")
    format = models.CharField(max_length=20, default="csv")
    storage_key = models.CharField(max_length=500)
    generated_at = models.DateTimeField()
