import uuid

from django.conf import settings
from django.db import models

from organization.models import TenantRecord


class Announcement(TenantRecord):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    title = models.CharField(max_length=180)
    body = models.TextField()
    department = models.ForeignKey("organization.Department", null=True, blank=True, on_delete=models.SET_NULL, related_name="announcements")
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    pinned = models.BooleanField(default=False)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="mlvhr_announcements")

    class Meta:
        ordering = ["-pinned", "-created_at"]


class Survey(TenantRecord):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ACTIVE = "active", "Active"
        CLOSED = "closed", "Closed"

    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    department = models.ForeignKey("organization.Department", null=True, blank=True, on_delete=models.SET_NULL, related_name="engagement_surveys")
    anonymous = models.BooleanField(default=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_engagement_surveys")

    class Meta:
        ordering = ["-created_at"]


class SurveyQuestion(TenantRecord):
    class QuestionType(models.TextChoices):
        TEXT = "text", "Text"
        RATING = "rating", "Rating"
        CHOICE = "choice", "Single choice"

    survey = models.ForeignKey(Survey, on_delete=models.CASCADE, related_name="questions")
    prompt = models.CharField(max_length=500)
    question_type = models.CharField(max_length=10, choices=QuestionType.choices, default=QuestionType.TEXT)
    options = models.JSONField(default=list, blank=True)
    required = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "created_at"]


class SurveyResponse(TenantRecord):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    survey = models.ForeignKey(Survey, on_delete=models.CASCADE, related_name="responses")
    respondent = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="engagement_survey_responses")
    respondent_key = models.CharField(max_length=64)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-submitted_at"]
        constraints = [models.UniqueConstraint(fields=["survey", "respondent_key"], name="engagement_survey_one_response_per_member")]


class SurveyAnswer(TenantRecord):
    response = models.ForeignKey(SurveyResponse, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(SurveyQuestion, on_delete=models.CASCADE, related_name="answers")
    answer = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["response", "question"], name="engagement_answer_once_per_question")]


class Recognition(TenantRecord):
    class Visibility(models.TextChoices):
        COMPANY = "company", "Company visible"
        PRIVATE = "private", "Private to recipient"

    recipient = models.ForeignKey("organization.Employee", on_delete=models.CASCADE, related_name="recognitions_received")
    sent_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recognitions_sent")
    badge = models.CharField(max_length=80, default="Thank you")
    message = models.CharField(max_length=700)
    visibility = models.CharField(max_length=10, choices=Visibility.choices, default=Visibility.COMPANY)

    class Meta:
        ordering = ["-created_at"]
