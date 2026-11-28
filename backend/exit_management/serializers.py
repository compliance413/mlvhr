from rest_framework import serializers
from organization.models import Employee
from .models import ExitCase, ClearanceTask, FinalSettlement

class ExitCaseSerializer(serializers.ModelSerializer):
    employee = serializers.PrimaryKeyRelatedField(queryset=Employee.objects.all(), required=False)
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    employee_number = serializers.CharField(source="employee.employee_number", read_only=True)
    class Meta:
        model = ExitCase
        fields = ["id", "tenant", "employee", "employee_name", "employee_number", "reason", "requested_last_day", "approved_last_day", "status", "submitted_at", "reviewed_by", "reviewed_at", "review_note", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "employee_name", "employee_number", "approved_last_day", "status", "submitted_at", "reviewed_by", "reviewed_at", "review_note", "created_at", "updated_at"]
    def validate(self, attrs):
        request = self.context["request"]
        employee = attrs.get("employee", getattr(self.instance, "employee", None))
        if employee is None:
            if request.membership.role in {"hr_admin", "payroll_admin"}:
                raise serializers.ValidationError({"employee": "Select an employee."})
            return attrs
        if employee.tenant_id != request.tenant.id or employee.status != Employee.Status.ACTIVE:
            raise serializers.ValidationError({"employee": "Select an active employee in this company."})
        if employee.user_id != request.user.id and request.membership.role not in {"hr_admin", "payroll_admin"}:
            raise serializers.ValidationError({"employee": "Employees may submit only their own resignation."})
        if attrs.get("requested_last_day", getattr(self.instance, "requested_last_day", None)) < employee.hire_date:
            raise serializers.ValidationError({"requested_last_day": "Last working day cannot be before hire date."})
        return attrs

class ClearanceTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = ClearanceTask
        fields = ["id", "tenant", "exit_case", "title", "department", "assigned_to", "status", "note", "completed_at", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "status", "completed_at", "created_at", "updated_at"]
    def validate_exit_case(self, value):
        if value.tenant_id != self.context["request"].tenant.id or value.status != ExitCase.Status.APPROVED:
            raise serializers.ValidationError("Clearance tasks require an approved exit case in this company.")
        return value

class FinalSettlementSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="exit_case.employee.legal_name", read_only=True)
    employee_number = serializers.CharField(source="exit_case.employee.employee_number", read_only=True)
    class Meta:
        model = FinalSettlement
        fields = ["id", "tenant", "exit_case", "employee_name", "employee_number", "salary_due", "leave_encashment", "gratuity", "bonus_and_other", "deductions", "net_amount", "status", "payment_date", "note", "prepared_by", "updated_at"]
        read_only_fields = ["id", "tenant", "employee_name", "employee_number", "net_amount", "prepared_by", "updated_at"]
    def validate_exit_case(self, value):
        if value.tenant_id != self.context["request"].tenant.id or value.status != ExitCase.Status.APPROVED:
            raise serializers.ValidationError("Settlement requires an approved exit case in this company.")
        return value
    def validate(self, attrs):
        instance = self.instance
        values = {key: attrs.get(key, getattr(instance, key, 0) if instance else 0) for key in ("salary_due", "leave_encashment", "gratuity", "bonus_and_other", "deductions")}
        net = sum(values[key] for key in ("salary_due", "leave_encashment", "gratuity", "bonus_and_other")) - values["deductions"]
        if net < 0:
            raise serializers.ValidationError({"deductions": "Deductions cannot exceed the gross settlement amount."})
        attrs["net_amount"] = net
        if attrs.get("status", getattr(instance, "status", "draft")) == "paid" and not attrs.get("payment_date", getattr(instance, "payment_date", None)):
            raise serializers.ValidationError({"payment_date": "Enter the payment date before marking the settlement paid."})
        return attrs
