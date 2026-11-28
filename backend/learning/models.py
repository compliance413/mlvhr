from django.conf import settings
from django.db import models

from organization.models import TenantRecord


class Course(TenantRecord):
    class DeliveryMode(models.TextChoices):
        SELF_PACED = "self_paced", "Self paced"
        INSTRUCTOR_LED = "instructor_led", "Instructor led"
        EXTERNAL = "external", "External course"

    code = models.CharField(max_length=40)
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=100, blank=True)
    provider = models.CharField(max_length=140, blank=True)
    duration_hours = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    delivery_mode = models.CharField(max_length=16, choices=DeliveryMode.choices, default=DeliveryMode.SELF_PACED)
    course_url = models.URLField(blank=True)
    certificate_awarded = models.BooleanField(default=False)
    active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_learning_courses")

    class Meta:
        ordering = ["title"]
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="learning_course_tenant_code_uniq")]


class LearningAssignment(TenantRecord):
    class Status(models.TextChoices):
        ASSIGNED = "assigned", "Assigned"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="assignments")
    employee = models.ForeignKey("organization.Employee", on_delete=models.CASCADE, related_name="learning_assignments")
    assigned_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_learning_assignments")
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ASSIGNED)
    progress = models.PositiveSmallIntegerField(default=0)
    score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    assigned_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    certificate_key = models.CharField(max_length=500, blank=True, editable=False)

    class Meta:
        ordering = ["status", "due_date", "employee__legal_name"]
        constraints = [models.UniqueConstraint(fields=["tenant", "course", "employee"], name="learning_assignment_unique_course_employee")]
