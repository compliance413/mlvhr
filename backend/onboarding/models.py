from django.conf import settings
from django.db import models

from organization.models import TenantRecord


class OnboardingTemplate(TenantRecord):
    name = models.CharField(max_length=140)
    description = models.CharField(max_length=500, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["tenant", "name"], name="onboard_template_tenant_name_uniq")]

    def __str__(self):
        return self.name


class OnboardingTemplateTask(TenantRecord):
    class TaskType(models.TextChoices):
        CHECKLIST = "checklist", "Checklist"
        DOCUMENT = "document", "Document collection"
        ASSET = "asset", "Asset allocation"
        INDUCTION = "induction", "Induction"

    class AssignedRole(models.TextChoices):
        EMPLOYEE = "employee", "Employee"
        HR = "hr", "HR"
        MANAGER = "manager", "Manager"

    template = models.ForeignKey(OnboardingTemplate, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=180)
    description = models.CharField(max_length=700, blank=True)
    task_type = models.CharField(max_length=16, choices=TaskType.choices, default=TaskType.CHECKLIST)
    assigned_role = models.CharField(max_length=12, choices=AssignedRole.choices, default=AssignedRole.EMPLOYEE)
    due_offset_days = models.PositiveSmallIntegerField(default=7)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "created_at"]


class OnboardingCase(TenantRecord):
    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    employee = models.ForeignKey("organization.Employee", on_delete=models.PROTECT, related_name="onboarding_cases")
    template = models.ForeignKey(OnboardingTemplate, on_delete=models.PROTECT, related_name="cases")
    start_date = models.DateField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.IN_PROGRESS)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_onboarding_cases")
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-start_date", "employee__legal_name"]
        constraints = [models.UniqueConstraint(fields=["tenant", "employee"], name="onboard_case_tenant_employee_uniq")]


class OnboardingTask(TenantRecord):
    class TaskType(models.TextChoices):
        CHECKLIST = "checklist", "Checklist"
        DOCUMENT = "document", "Document collection"
        ASSET = "asset", "Asset allocation"
        INDUCTION = "induction", "Induction"

    class AssignedRole(models.TextChoices):
        EMPLOYEE = "employee", "Employee"
        HR = "hr", "HR"
        MANAGER = "manager", "Manager"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"

    onboarding_case = models.ForeignKey(OnboardingCase, on_delete=models.CASCADE, related_name="tasks")
    template_task = models.ForeignKey(OnboardingTemplateTask, null=True, blank=True, on_delete=models.SET_NULL, related_name="instances")
    title = models.CharField(max_length=180)
    description = models.CharField(max_length=700, blank=True)
    task_type = models.CharField(max_length=16, choices=TaskType.choices, default=TaskType.CHECKLIST)
    assigned_role = models.CharField(max_length=12, choices=AssignedRole.choices, default=AssignedRole.EMPLOYEE)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="onboarding_tasks")
    due_date = models.DateField(null=True, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="completed_onboarding_tasks")

    class Meta:
        ordering = ["sort_order", "due_date", "created_at"]


class OnboardingDocument(TenantRecord):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending review"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Needs correction"

    onboarding_case = models.ForeignKey(OnboardingCase, on_delete=models.CASCADE, related_name="documents")
    document_type = models.CharField(max_length=60)
    display_name = models.CharField(max_length=180)
    storage_key = models.CharField(max_length=500, editable=False)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="onboarding_documents")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="reviewed_onboarding_documents")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at"]
