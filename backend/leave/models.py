import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models


class TenantRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey("tenants.Tenant", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class LeaveType(TenantRecord):
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=30)
    paid = models.BooleanField(default=True)
    requires_document = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="leave_type_tenant_code_uniq")]

    def __str__(self):
        return f"{self.name} ({self.code})"


class LeavePolicy(TenantRecord):
    name = models.CharField(max_length=120)
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    working_days = models.JSONField(default=list, help_text="Python weekday numbers: Monday=0 through Sunday=6")
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name", "-effective_from"]


class LeavePolicyEntitlement(TenantRecord):
    class AccrualFrequency(models.TextChoices):
        MONTHLY = "monthly", "Monthly"
        ANNUAL = "annual", "Annual"
        NONE = "none", "No automatic accrual"

    policy = models.ForeignKey(LeavePolicy, on_delete=models.CASCADE, related_name="entitlements")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="policy_entitlements")
    annual_entitlement = models.DecimalField(max_digits=7, decimal_places=2, default=Decimal("0.00"))
    accrual_frequency = models.CharField(max_length=12, choices=AccrualFrequency.choices, default=AccrualFrequency.MONTHLY)
    carry_forward_limit = models.DecimalField(max_digits=7, decimal_places=2, default=Decimal("0.00"))
    negative_allowed = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["policy", "leave_type"], name="leave_entitlement_policy_type_uniq")]


class EmployeeLeaveAssignment(TenantRecord):
    employee = models.ForeignKey("organization.Employee", on_delete=models.CASCADE, related_name="leave_assignments")
    policy = models.ForeignKey(LeavePolicy, on_delete=models.PROTECT, related_name="employee_assignments")
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-effective_from"]
        indexes = [models.Index(fields=["tenant", "employee", "effective_from"])]


class LeaveBalanceTransaction(TenantRecord):
    class TransactionType(models.TextChoices):
        ACCRUAL = "accrual", "Accrual"
        OPENING = "opening", "Opening balance"
        ADJUSTMENT = "adjustment", "Adjustment"
        REQUEST = "request", "Approved leave"
        REVERSAL = "reversal", "Reversal"
        CARRY_FORWARD = "carry_forward", "Carry forward adjustment"

    employee = models.ForeignKey("organization.Employee", on_delete=models.CASCADE, related_name="leave_balance_transactions")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="balance_transactions")
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    transaction_type = models.CharField(max_length=16, choices=TransactionType.choices)
    effective_date = models.DateField()
    source_reference = models.CharField(max_length=100, blank=True)
    note = models.CharField(max_length=500, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="leave_balance_transactions")

    class Meta:
        ordering = ["-effective_date", "-created_at"]
        indexes = [models.Index(fields=["tenant", "employee", "leave_type", "effective_date"])]
        constraints = [models.UniqueConstraint(fields=["tenant", "employee", "leave_type", "transaction_type", "source_reference"], condition=~models.Q(source_reference=""), name="leave_transaction_source_uniq")]


class LeaveRequest(TenantRecord):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    employee = models.ForeignKey("organization.Employee", on_delete=models.CASCADE, related_name="leave_requests")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT, related_name="leave_requests")
    supporting_document = models.ForeignKey("organization.EmployeeDocument", null=True, blank=True, on_delete=models.SET_NULL, related_name="leave_requests")
    start_date = models.DateField()
    end_date = models.DateField()
    requested_days = models.DecimalField(max_digits=6, decimal_places=2)
    reason = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="leave_decisions")
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["tenant", "employee", "start_date"])]
