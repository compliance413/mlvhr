from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from organization.models import Employee, EmployeeDocument
from .models import EmployeeLeaveAssignment, LeaveBalanceTransaction, LeavePolicy, LeavePolicyEntitlement, LeaveRequest, LeaveType
from .services import available_entitlement, balance_for, leave_days


class LeaveTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = LeaveType
        fields = ["id", "name", "code", "paid", "requires_document", "active", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_code(self, value):
        return value.strip().upper()


class LeavePolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = LeavePolicy
        fields = ["id", "name", "effective_from", "effective_to", "working_days", "active", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_working_days(self, value):
        if not isinstance(value, list) or any(type(day) is not int or day < 0 or day > 6 for day in value):
            raise serializers.ValidationError("Use weekday numbers from 0 (Monday) to 6 (Sunday).")
        if len(value) != len(set(value)):
            raise serializers.ValidationError("Each weekday can be listed only once.")
        return value

    def validate(self, attrs):
        start = attrs.get("effective_from", getattr(self.instance, "effective_from", None))
        end = attrs.get("effective_to", getattr(self.instance, "effective_to", None))
        if start and end and end < start:
            raise serializers.ValidationError({"effective_to": "The end date must be on or after the start date."})
        return attrs


class LeavePolicyEntitlementSerializer(serializers.ModelSerializer):
    policy_name = serializers.CharField(source="policy.name", read_only=True)
    leave_type_name = serializers.CharField(source="leave_type.name", read_only=True)
    leave_type_code = serializers.CharField(source="leave_type.code", read_only=True)

    class Meta:
        model = LeavePolicyEntitlement
        fields = ["id", "policy", "policy_name", "leave_type", "leave_type_name", "leave_type_code", "annual_entitlement", "accrual_frequency", "carry_forward_limit", "negative_allowed"]
        read_only_fields = ["id"]

    def validate(self, attrs):
        tenant = self.context["request"].tenant
        policy = attrs.get("policy", getattr(self.instance, "policy", None))
        leave_type = attrs.get("leave_type", getattr(self.instance, "leave_type", None))
        if policy and policy.tenant_id != tenant.id:
            raise serializers.ValidationError({"policy": "Choose a policy in the selected company."})
        if leave_type and leave_type.tenant_id != tenant.id:
            raise serializers.ValidationError({"leave_type": "Choose a leave type in the selected company."})
        for field in ("annual_entitlement", "carry_forward_limit"):
            value = attrs.get(field, getattr(self.instance, field, Decimal("0.00")))
            if value < 0:
                raise serializers.ValidationError({field: "This value cannot be negative."})
        return attrs


class EmployeeLeaveAssignmentSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    employee_number = serializers.CharField(source="employee.employee_number", read_only=True)
    policy_name = serializers.CharField(source="policy.name", read_only=True)

    class Meta:
        model = EmployeeLeaveAssignment
        fields = ["id", "employee", "employee_name", "employee_number", "policy", "policy_name", "effective_from", "effective_to", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        tenant = self.context["request"].tenant
        employee = attrs.get("employee", getattr(self.instance, "employee", None))
        policy = attrs.get("policy", getattr(self.instance, "policy", None))
        start = attrs.get("effective_from", getattr(self.instance, "effective_from", None))
        end = attrs.get("effective_to", getattr(self.instance, "effective_to", None))
        if employee and employee.tenant_id != tenant.id:
            raise serializers.ValidationError({"employee": "Choose an employee in the selected company."})
        if policy and policy.tenant_id != tenant.id:
            raise serializers.ValidationError({"policy": "Choose a policy in the selected company."})
        if start and end and end < start:
            raise serializers.ValidationError({"effective_to": "The end date must be on or after the start date."})
        if employee and start:
            conflicts = EmployeeLeaveAssignment.objects.filter(tenant=tenant, employee=employee)
            if self.instance:
                conflicts = conflicts.exclude(pk=self.instance.pk)
            if end:
                conflicts = conflicts.filter(effective_from__lte=end)
            from django.db.models import Q
            conflicts = conflicts.filter(Q(effective_to__isnull=True) | Q(effective_to__gte=start))
            if conflicts.exists():
                raise serializers.ValidationError("This employee already has a leave policy assignment for overlapping dates.")
        return attrs


class LeaveRequestSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    employee_number = serializers.CharField(source="employee.employee_number", read_only=True)
    leave_type_name = serializers.CharField(source="leave_type.name", read_only=True)
    decided_by_name = serializers.CharField(source="decided_by.full_name", read_only=True, default="")
    supporting_document_name = serializers.CharField(source="supporting_document.display_name", read_only=True, default="")

    class Meta:
        model = LeaveRequest
        fields = ["id", "employee", "employee_name", "employee_number", "leave_type", "leave_type_name", "supporting_document", "supporting_document_name", "start_date", "end_date", "requested_days", "reason", "status", "decided_by_name", "decided_at", "decision_note", "created_at"]
        read_only_fields = ["id", "employee", "requested_days", "status", "decided_by_name", "decided_at", "decision_note", "created_at"]

    def validate_leave_type(self, value):
        if value.tenant_id != self.context["request"].tenant.id or not value.active:
            raise serializers.ValidationError("Choose an active leave type in the selected company.")
        return value

    def validate_supporting_document(self, value):
        request = self.context["request"]
        if value and (value.tenant_id != request.tenant.id or value.employee_id != request.employee_profile_id):
            raise serializers.ValidationError("Choose a document belonging to your employee profile in this company.")
        if value and value.visibility != EmployeeDocument.Visibility.EMPLOYEE:
            raise serializers.ValidationError("The selected document is not available for employee leave requests.")
        return value

    def validate(self, attrs):
        request = self.context["request"]
        start = attrs.get("start_date")
        end = attrs.get("end_date")
        leave_type = attrs.get("leave_type")
        if not request.employee_profile_id:
            raise serializers.ValidationError("Your MLVHR login is not linked to an employee profile.")
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "The end date must be on or after the start date."})
        if start and start < timezone.localdate():
            raise serializers.ValidationError({"start_date": "Leave requests must start today or later."})
        if not (start and end and leave_type):
            return attrs
        employee = Employee.objects.get(pk=request.employee_profile_id, tenant=request.tenant)
        assignment, entitlement = available_entitlement(employee, leave_type, start, end)
        if not assignment or not entitlement:
            raise serializers.ValidationError({"leave_type": "No active policy entitlement covers this employee and date range."})
        days = leave_days(employee, assignment.policy, start, end)
        if days <= 0:
            raise serializers.ValidationError({"start_date": "The selected dates contain no working days under this leave policy."})
        overlaps = LeaveRequest.objects.filter(
            tenant=request.tenant,
            employee=employee,
            status__in=[LeaveRequest.Status.PENDING, LeaveRequest.Status.APPROVED],
            start_date__lte=end,
            end_date__gte=start,
        )
        if self.instance:
            overlaps = overlaps.exclude(pk=self.instance.pk)
        if overlaps.exists():
            raise serializers.ValidationError("This request overlaps another pending or approved leave request.")
        current_balance = balance_for(employee, leave_type)
        if current_balance < days and not entitlement.negative_allowed:
            raise serializers.ValidationError({"leave_type": f"Insufficient balance: {current_balance} day(s) available, {days} requested."})
        document = attrs.get("supporting_document", getattr(self.instance, "supporting_document", None))
        if leave_type.requires_document and not document:
            raise serializers.ValidationError({"supporting_document": "A supporting employee-visible document is required for this leave type."})
        self.computed_days = days
        return attrs


class LeaveBalanceTransactionSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    leave_type_name = serializers.CharField(source="leave_type.name", read_only=True)

    class Meta:
        model = LeaveBalanceTransaction
        fields = ["id", "employee", "employee_name", "leave_type", "leave_type_name", "amount", "transaction_type", "effective_date", "source_reference", "note", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        tenant = self.context["request"].tenant
        employee = attrs.get("employee")
        leave_type = attrs.get("leave_type")
        if employee.tenant_id != tenant.id:
            raise serializers.ValidationError({"employee": "Choose an employee in the selected company."})
        if leave_type.tenant_id != tenant.id:
            raise serializers.ValidationError({"leave_type": "Choose a leave type in the selected company."})
        if attrs.get("transaction_type") not in {LeaveBalanceTransaction.TransactionType.OPENING, LeaveBalanceTransaction.TransactionType.ADJUSTMENT}:
            raise serializers.ValidationError({"transaction_type": "Use opening or adjustment for manual balance transactions."})
        if attrs.get("source_reference"):
            raise serializers.ValidationError({"source_reference": "Source references are generated by MLVHR."})
        return attrs
