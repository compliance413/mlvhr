import uuid

from django.conf import settings
from django.db import models


class TenantRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey("tenants.Tenant", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Shift(TenantRecord):
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=30)
    start_time = models.TimeField()
    end_time = models.TimeField()
    break_minutes = models.PositiveSmallIntegerField(default=0)
    grace_minutes = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="attendance_shift_tenant_code_uniq")]

    def __str__(self):
        return f"{self.name} ({self.code})"


class EmployeeShiftAssignment(TenantRecord):
    employee = models.ForeignKey("organization.Employee", on_delete=models.CASCADE, related_name="shift_assignments")
    shift = models.ForeignKey(Shift, on_delete=models.PROTECT, related_name="assignments")
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="shift_assignments_created")

    class Meta:
        ordering = ["-effective_from"]
        indexes = [models.Index(fields=["tenant", "employee", "effective_from"])]


class HolidayCalendar(TenantRecord):
    name = models.CharField(max_length=100)
    location = models.ForeignKey("organization.Location", null=True, blank=True, on_delete=models.PROTECT, related_name="holiday_calendars")

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["tenant", "name", "location"], name="attendance_calendar_tenant_name_location_uniq")]

    def __str__(self):
        return self.name


class Holiday(TenantRecord):
    calendar = models.ForeignKey(HolidayCalendar, on_delete=models.CASCADE, related_name="holidays")
    holiday_date = models.DateField()
    name = models.CharField(max_length=120)
    optional = models.BooleanField(default=False)

    class Meta:
        ordering = ["holiday_date", "name"]
        constraints = [models.UniqueConstraint(fields=["calendar", "holiday_date"], name="attendance_holiday_calendar_date_uniq")]


class AttendanceRecord(TenantRecord):
    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETE = "complete", "Complete"
        REGULARIZED = "regularized", "Regularized"

    class Source(models.TextChoices):
        SELF_SERVICE = "self_service", "Self service"
        REGULARIZATION = "regularization", "Regularization"
        ADMIN = "admin", "Administrator"

    employee = models.ForeignKey("organization.Employee", on_delete=models.CASCADE, related_name="attendance_records")
    work_date = models.DateField()
    check_in_at = models.DateTimeField(null=True, blank=True)
    check_out_at = models.DateTimeField(null=True, blank=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.SELF_SERVICE)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.IN_PROGRESS)
    worked_minutes = models.PositiveIntegerField(default=0)
    overtime_minutes = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-work_date", "employee__legal_name"]
        constraints = [models.UniqueConstraint(fields=["tenant", "employee", "work_date"], name="attendance_record_employee_date_uniq")]
        indexes = [models.Index(fields=["tenant", "work_date"]), models.Index(fields=["tenant", "employee", "work_date"])]


class RegularizationRequest(TenantRecord):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    employee = models.ForeignKey("organization.Employee", on_delete=models.CASCADE, related_name="regularization_requests")
    work_date = models.DateField()
    requested_check_in = models.DateTimeField()
    requested_check_out = models.DateTimeField()
    reason = models.CharField(max_length=500)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="attendance_decisions")
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at"]
