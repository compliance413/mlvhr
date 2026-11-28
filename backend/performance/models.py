from django.conf import settings
from django.db import models

from organization.models import TenantRecord


class PerformanceCycle(TenantRecord):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"

    name = models.CharField(max_length=140)
    start_date = models.DateField()
    end_date = models.DateField()
    self_review_due = models.DateField(null=True, blank=True)
    manager_review_due = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PLANNED)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_performance_cycles")

    class Meta:
        ordering = ["-start_date"]
        constraints = [models.UniqueConstraint(fields=["tenant", "name"], name="performance_cycle_tenant_name_uniq")]


class Goal(TenantRecord):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    cycle = models.ForeignKey(PerformanceCycle, on_delete=models.PROTECT, related_name="goals")
    employee = models.ForeignKey("organization.Employee", on_delete=models.CASCADE, related_name="performance_goals")
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    success_measure = models.CharField(max_length=240, blank=True)
    target_value = models.CharField(max_length=100, blank=True)
    progress = models.PositiveSmallIntegerField(default=0)
    weight = models.PositiveSmallIntegerField(default=0)
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_performance_goals")

    class Meta:
        ordering = ["employee__legal_name", "due_date", "title"]


class PerformanceReview(TenantRecord):
    class ReviewType(models.TextChoices):
        SELF = "self", "Self review"
        MANAGER = "manager", "Manager review"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        APPROVED = "approved", "Approved"

    cycle = models.ForeignKey(PerformanceCycle, on_delete=models.PROTECT, related_name="reviews")
    employee = models.ForeignKey("organization.Employee", on_delete=models.CASCADE, related_name="performance_reviews")
    review_type = models.CharField(max_length=10, choices=ReviewType.choices)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="performance_reviews_to_write")
    self_reflection = models.TextField(blank=True)
    manager_feedback = models.TextField(blank=True)
    rating = models.DecimalField(max_digits=3, decimal_places=1, null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="approved_performance_reviews")
    approved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["employee__legal_name", "review_type"]
        constraints = [models.UniqueConstraint(fields=["tenant", "cycle", "employee", "review_type"], name="performance_review_cycle_employee_type_uniq")]


class FeedbackRequest(TenantRecord):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        COMPLETED = "completed", "Completed"

    review = models.ForeignKey(PerformanceReview, on_delete=models.CASCADE, related_name="feedback_requests")
    requested_from = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="performance_feedback_requests")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="sent_performance_feedback_requests")
    due_date = models.DateField(null=True, blank=True)
    anonymous = models.BooleanField(default=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["due_date", "created_at"]
        constraints = [models.UniqueConstraint(fields=["review", "requested_from"], name="performance_feedback_request_once")]


class PeerFeedback(TenantRecord):
    request = models.OneToOneField(FeedbackRequest, on_delete=models.CASCADE, related_name="feedback")
    rating = models.DecimalField(max_digits=3, decimal_places=1, null=True, blank=True)
    strengths = models.TextField(blank=True)
    development_areas = models.TextField(blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)

