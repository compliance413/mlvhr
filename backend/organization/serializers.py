from rest_framework import serializers
from .models import Department, Designation, Employee, EmployeeDocument, EmployeeProfileChangeRequest, EmploymentHistory, Location


class TenantModelSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(read_only=True)
    tenant = serializers.UUIDField(source="tenant_id", read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)

    def validate_parent(self, value):
        if value and value.tenant_id != self.context["request"].tenant.id:
            raise serializers.ValidationError("Choose a department in the selected company.")
        current = value
        while self.instance and current:
            if current.pk == self.instance.pk:
                raise serializers.ValidationError("A department cannot be its own ancestor.")
            current = current.parent
        return value


class DepartmentSerializer(TenantModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "tenant", "name", "code", "parent", "created_at", "updated_at"]

    def validate_code(self, value):
        return value.strip().upper()


class LocationSerializer(TenantModelSerializer):
    class Meta:
        model = Location
        fields = ["id", "tenant", "name", "code", "address", "city", "state", "postal_code", "timezone", "created_at", "updated_at"]

    def validate_code(self, value):
        return value.strip().upper()


class DesignationSerializer(TenantModelSerializer):
    class Meta:
        model = Designation
        fields = ["id", "tenant", "title", "code", "level", "created_at", "updated_at"]

    def validate_code(self, value):
        return value.strip().upper()


class EmployeeSerializer(TenantModelSerializer):
    date_of_birth = serializers.DateField(required=False, allow_null=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    designation_title = serializers.CharField(source="designation.title", read_only=True)
    location_name = serializers.CharField(source="location.name", read_only=True)
    manager_name = serializers.CharField(source="manager.legal_name", read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = Employee
        fields = ["id", "tenant", "user", "user_email", "employee_number", "legal_name", "preferred_name", "work_email", "phone", "date_of_birth", "address", "department", "department_name", "designation", "designation_title", "location", "location_name", "manager", "manager_name", "employment_type", "status", "hire_date", "exit_date", "created_at", "updated_at"]
        read_only_fields = ["status", "exit_date"]

    def _same_tenant(self, field, obj):
        if obj and obj.tenant_id != self.context["request"].tenant.id:
            raise serializers.ValidationError(f"Choose a {field} in the selected company.")

    def validate_department(self, value):
        self._same_tenant("department", value)
        return value

    def validate_designation(self, value):
        self._same_tenant("designation", value)
        return value

    def validate_location(self, value):
        self._same_tenant("location", value)
        return value

    def validate_manager(self, value):
        self._same_tenant("manager", value)
        current = value
        while self.instance and current:
            if current.pk == self.instance.pk:
                raise serializers.ValidationError("The reporting relationship would create a cycle.")
            current = current.manager
        return value

    def validate_user(self, value):
        if value and not value.tenant_memberships.filter(tenant=self.context["request"].tenant, status="active").exists():
            raise serializers.ValidationError("The linked user must be an active member of this company.")
        return value

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if request and request.membership.role == "manager" and instance.user_id != request.user.id:
            for field in ("phone", "date_of_birth", "address"):
                data.pop(field, None)
        return data


class EmploymentHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = EmploymentHistory
        fields = ["id", "effective_from", "effective_to", "department_name", "designation_title", "manager_name", "employment_type", "reason", "created_at"]


class EmployeeDocumentSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(read_only=True)
    uploaded_by_name = serializers.CharField(source="uploaded_by.full_name", read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    storage_key = serializers.CharField(read_only=True)
    file = serializers.FileField(write_only=True, required=True)

    class Meta:
        model = EmployeeDocument
        fields = ["id", "document_type", "display_name", "storage_key", "uploaded_by_name", "visibility", "expires_at", "created_at"]
        fields += ["file"]

    def validate_file(self, file_obj):
        if file_obj.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("Files must be 10 MB or smaller.")
        allowed = {".pdf", ".png", ".jpg", ".jpeg", ".docx"}
        import os
        if os.path.splitext(file_obj.name)[1].lower() not in allowed:
            raise serializers.ValidationError("Upload a PDF, PNG, JPG, JPEG, or DOCX file.")
        return file_obj


class EmployeeProfileChangeRequestSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    employee_number = serializers.CharField(source="employee.employee_number", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.full_name", read_only=True)

    class Meta:
        model = EmployeeProfileChangeRequest
        fields = ["id", "employee", "employee_name", "employee_number", "requested_changes", "reason", "status", "reviewed_by_name", "reviewed_at", "review_note", "created_at"]
        read_only_fields = ["id", "employee", "status", "reviewed_by_name", "reviewed_at", "review_note", "created_at"]

    def validate_requested_changes(self, value):
        allowed = {"preferred_name", "work_email", "phone", "address", "date_of_birth"}
        if not isinstance(value, dict) or not value:
            raise serializers.ValidationError("Provide at least one profile field to update.")
        unknown = set(value) - allowed
        if unknown:
            raise serializers.ValidationError(f"These fields cannot be changed through self-service: {', '.join(sorted(unknown))}.")
        if any(not isinstance(item, (str, type(None))) for item in value.values()):
            raise serializers.ValidationError("Profile values must be text or null.")
        if "work_email" in value and value["work_email"]:
            email = serializers.EmailField(allow_blank=True)
            value["work_email"] = email.run_validation(value["work_email"])
        if "date_of_birth" in value and value["date_of_birth"]:
            date_field = serializers.DateField()
            value["date_of_birth"] = date_field.run_validation(value["date_of_birth"]).isoformat()
        return value

