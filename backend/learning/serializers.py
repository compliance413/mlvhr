from rest_framework import serializers

from organization.models import Employee
from .models import Course, LearningAssignment


class CourseSerializer(serializers.ModelSerializer):
    assignment_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Course
        fields = ["id", "tenant", "code", "title", "description", "category", "provider", "duration_hours", "delivery_mode", "course_url", "certificate_awarded", "active", "created_by", "assignment_count", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "created_by", "assignment_count", "created_at", "updated_at"]

    def validate_code(self, value):
        value = value.strip().upper()
        duplicate = Course.objects.filter(tenant=self.context["request"].tenant, code=value)
        if self.instance:
            duplicate = duplicate.exclude(pk=self.instance.pk)
        if duplicate.exists():
            raise serializers.ValidationError("A course with this code already exists.")
        return value


class LearningAssignmentSerializer(serializers.ModelSerializer):
    course_title = serializers.CharField(source="course.title", read_only=True)
    course_code = serializers.CharField(source="course.code", read_only=True)
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    employee_number = serializers.CharField(source="employee.employee_number", read_only=True)
    certificate_available = serializers.SerializerMethodField()

    class Meta:
        model = LearningAssignment
        fields = ["id", "tenant", "course", "course_title", "course_code", "employee", "employee_name", "employee_number", "assigned_by", "due_date", "status", "progress", "score", "assigned_at", "started_at", "completed_at", "certificate_available", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "assigned_by", "status", "progress", "score", "assigned_at", "started_at", "completed_at", "certificate_available", "created_at", "updated_at"]

    def get_certificate_available(self, obj):
        return bool(obj.certificate_key)

    def validate(self, attrs):
        request = self.context["request"]
        course = attrs.get("course")
        employee = attrs.get("employee")
        if course and course.tenant_id != request.tenant.id:
            raise serializers.ValidationError({"course": "Choose a course in the selected company."})
        if course and not course.active:
            raise serializers.ValidationError({"course": "Only active courses can be assigned."})
        if employee and employee.tenant_id != request.tenant.id:
            raise serializers.ValidationError({"employee": "Choose an employee in the selected company."})
        if employee and employee.status != Employee.Status.ACTIVE:
            raise serializers.ValidationError({"employee": "Courses can only be assigned to active employees."})
        if course and employee and LearningAssignment.objects.filter(tenant=request.tenant, course=course, employee=employee).exists():
            raise serializers.ValidationError({"employee": "This course has already been assigned to the employee."})
        return attrs
