from rest_framework import serializers

from .models import OnboardingCase, OnboardingDocument, OnboardingTask, OnboardingTemplate, OnboardingTemplateTask


class OnboardingTemplateSerializer(serializers.ModelSerializer):
    task_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = OnboardingTemplate
        fields = ["id", "tenant", "name", "description", "active", "task_count", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "task_count", "created_at", "updated_at"]


class OnboardingTemplateTaskSerializer(serializers.ModelSerializer):
    template_name = serializers.CharField(source="template.name", read_only=True)

    class Meta:
        model = OnboardingTemplateTask
        fields = ["id", "tenant", "template", "template_name", "title", "description", "task_type", "assigned_role", "due_offset_days", "sort_order", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "template_name", "created_at", "updated_at"]

    def validate_template(self, value):
        if value.tenant_id != self.context["request"].tenant.id:
            raise serializers.ValidationError("Choose a template in the selected company.")
        return value


class OnboardingCaseSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    employee_number = serializers.CharField(source="employee.employee_number", read_only=True)
    template_name = serializers.CharField(source="template.name", read_only=True)
    task_count = serializers.IntegerField(read_only=True)
    completed_task_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = OnboardingCase
        fields = ["id", "tenant", "employee", "employee_name", "employee_number", "template", "template_name", "start_date", "status", "created_by", "completed_at", "task_count", "completed_task_count", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "status", "created_by", "completed_at", "task_count", "completed_task_count", "created_at", "updated_at"]

    def validate(self, attrs):
        tenant_id = self.context["request"].tenant.id
        employee = attrs.get("employee")
        template = attrs.get("template")
        if employee and employee.tenant_id != tenant_id:
            raise serializers.ValidationError({"employee": "Choose an employee in the selected company."})
        if template and template.tenant_id != tenant_id:
            raise serializers.ValidationError({"template": "Choose a template in the selected company."})
        if template and not template.active:
            raise serializers.ValidationError({"template": "Choose an active onboarding template."})
        if employee and not self.instance and OnboardingCase.objects.filter(tenant_id=tenant_id, employee=employee).exists():
            raise serializers.ValidationError({"employee": "This employee already has an onboarding case."})
        return attrs


class OnboardingTaskSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="onboarding_case.employee.legal_name", read_only=True)
    case_employee = serializers.UUIDField(source="onboarding_case.employee_id", read_only=True)
    completed_by_name = serializers.CharField(source="completed_by.full_name", read_only=True)

    class Meta:
        model = OnboardingTask
        fields = ["id", "tenant", "onboarding_case", "case_employee", "employee_name", "template_task", "title", "description", "task_type", "assigned_role", "assigned_to", "due_date", "sort_order", "status", "completed_at", "completed_by", "completed_by_name", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "status", "completed_at", "completed_by", "completed_by_name", "created_at", "updated_at"]

    def validate(self, attrs):
        case = attrs.get("onboarding_case")
        if case and case.tenant_id != self.context["request"].tenant.id:
            raise serializers.ValidationError({"onboarding_case": "Choose an onboarding case in the selected company."})
        assigned_to = attrs.get("assigned_to")
        if assigned_to and not assigned_to.tenant_memberships.filter(tenant=self.context["request"].tenant, status="active").exists():
            raise serializers.ValidationError({"assigned_to": "Assignee must be an active company member."})
        return attrs


class OnboardingDocumentSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="onboarding_case.employee.legal_name", read_only=True)
    uploaded_by_name = serializers.CharField(source="uploaded_by.full_name", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.full_name", read_only=True)

    class Meta:
        model = OnboardingDocument
        fields = ["id", "tenant", "onboarding_case", "employee_name", "document_type", "display_name", "uploaded_by", "uploaded_by_name", "status", "reviewed_by_name", "reviewed_at", "review_note", "created_at"]
        read_only_fields = ["id", "tenant", "storage_key", "uploaded_by", "uploaded_by_name", "status", "reviewed_by_name", "reviewed_at", "review_note", "created_at"]
