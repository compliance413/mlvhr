from datetime import date, datetime, timedelta

from django.utils import timezone
from rest_framework import serializers

from organization.models import Employee
from .models import AttendanceRecord, EmployeeShiftAssignment, Holiday, HolidayCalendar, RegularizationRequest, Shift


class ShiftSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(read_only=True)

    class Meta:
        model = Shift
        fields = ["id", "name", "code", "start_time", "end_time", "break_minutes", "grace_minutes", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]

    def validate_code(self, value):
        return value.strip().upper()

    def validate(self, attrs):
        start_time = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end_time = attrs.get("end_time", getattr(self.instance, "end_time", None))
        if not start_time or not end_time:
            return attrs
        duration = datetime.combine(date.min, end_time) - datetime.combine(date.min, start_time)
        if duration.total_seconds() <= 0:
            duration += timedelta(days=1)
        break_minutes = attrs.get("break_minutes", getattr(self.instance, "break_minutes", 0))
        if break_minutes * 60 >= duration.total_seconds():
            raise serializers.ValidationError({"break_minutes": "Break time must be shorter than the shift."})
        return attrs


class EmployeeShiftAssignmentSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    employee_number = serializers.CharField(source="employee.employee_number", read_only=True)
    shift_name = serializers.CharField(source="shift.name", read_only=True)
    shift_code = serializers.CharField(source="shift.code", read_only=True)

    class Meta:
        model = EmployeeShiftAssignment
        fields = ["id", "employee", "employee_name", "employee_number", "shift", "shift_name", "shift_code", "effective_from", "effective_to", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        request = self.context["request"]
        employee = attrs.get("employee", getattr(self.instance, "employee", None))
        shift = attrs.get("shift", getattr(self.instance, "shift", None))
        if employee and employee.tenant_id != request.tenant.id:
            raise serializers.ValidationError({"employee": "Choose an employee in the selected company."})
        if shift and shift.tenant_id != request.tenant.id:
            raise serializers.ValidationError({"shift": "Choose a shift in the selected company."})
        start = attrs.get("effective_from", getattr(self.instance, "effective_from", None))
        end = attrs.get("effective_to", getattr(self.instance, "effective_to", None))
        if end and start and end < start:
            raise serializers.ValidationError({"effective_to": "The end date must be on or after the start date."})
        if employee and start:
            conflicts = EmployeeShiftAssignment.objects.filter(tenant=request.tenant, employee=employee)
            if self.instance:
                conflicts = conflicts.exclude(pk=self.instance.pk)
            if end:
                conflicts = conflicts.filter(effective_from__lte=end)
            if start:
                from django.db.models import Q
                conflicts = conflicts.filter(Q(effective_to__isnull=True) | Q(effective_to__gte=start))
            if conflicts.exists():
                raise serializers.ValidationError("This employee already has a shift assignment that overlaps these dates.")
        return attrs


class HolidayCalendarSerializer(serializers.ModelSerializer):
    location_name = serializers.CharField(source="location.name", read_only=True)

    class Meta:
        model = HolidayCalendar
        fields = ["id", "name", "location", "location_name", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_location(self, value):
        if value and value.tenant_id != self.context["request"].tenant.id:
            raise serializers.ValidationError("Choose a location in the selected company.")
        return value


class HolidaySerializer(serializers.ModelSerializer):
    calendar_name = serializers.CharField(source="calendar.name", read_only=True)

    class Meta:
        model = Holiday
        fields = ["id", "calendar", "calendar_name", "holiday_date", "name", "optional", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_calendar(self, value):
        if value.tenant_id != self.context["request"].tenant.id:
            raise serializers.ValidationError("Choose a calendar in the selected company.")
        return value


class AttendanceRecordSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    employee_number = serializers.CharField(source="employee.employee_number", read_only=True)
    department_name = serializers.CharField(source="employee.department.name", read_only=True, default="")

    class Meta:
        model = AttendanceRecord
        fields = ["id", "employee", "employee_name", "employee_number", "department_name", "work_date", "check_in_at", "check_out_at", "source", "status", "worked_minutes", "overtime_minutes"]
        read_only_fields = fields


class RegularizationRequestSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    employee_number = serializers.CharField(source="employee.employee_number", read_only=True)
    decided_by_name = serializers.CharField(source="decided_by.full_name", read_only=True, default="")

    class Meta:
        model = RegularizationRequest
        fields = ["id", "employee", "employee_name", "employee_number", "work_date", "requested_check_in", "requested_check_out", "reason", "status", "decided_by_name", "decided_at", "decision_note", "created_at"]
        read_only_fields = ["id", "employee", "status", "decided_by_name", "decided_at", "decision_note", "created_at"]

    def validate(self, attrs):
        request = self.context["request"]
        work_date = attrs.get("work_date")
        check_in = attrs.get("requested_check_in")
        check_out = attrs.get("requested_check_out")
        if work_date and check_in and timezone.localtime(check_in).date() != work_date:
            raise serializers.ValidationError({"requested_check_in": "Check-in must fall on the requested work date."})
        if work_date and check_out and timezone.localtime(check_out).date() != work_date and timezone.localtime(check_out).date() != work_date + timezone.timedelta(days=1):
            raise serializers.ValidationError({"requested_check_out": "Check-out must fall on the work date or the next date for an overnight shift."})
        if check_in and check_out and check_out <= check_in:
            raise serializers.ValidationError({"requested_check_out": "Check-out must be later than check-in."})
        if work_date and RegularizationRequest.objects.filter(
            tenant=request.tenant,
            employee_id=request.employee_profile_id,
            work_date=work_date,
            status=RegularizationRequest.Status.PENDING,
        ).exists():
            raise serializers.ValidationError({"work_date": "A pending regularization already exists for this date."})
        return attrs
