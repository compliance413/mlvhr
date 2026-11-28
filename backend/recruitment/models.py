from django.conf import settings
from django.db import models

from organization.models import TenantRecord
from organization.fields import EncryptedTextField


class JobRequisition(TenantRecord):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        OPEN = "open", "Open"
        ON_HOLD = "on_hold", "On hold"
        CLOSED = "closed", "Closed"
        CANCELLED = "cancelled", "Cancelled"

    code = models.CharField(max_length=30)
    title = models.CharField(max_length=160)
    department = models.ForeignKey("organization.Department", null=True, blank=True, on_delete=models.PROTECT, related_name="job_requisitions")
    location = models.ForeignKey("organization.Location", null=True, blank=True, on_delete=models.PROTECT, related_name="job_requisitions")
    hiring_manager = models.ForeignKey("organization.Employee", null=True, blank=True, on_delete=models.PROTECT, related_name="managed_requisitions")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="owned_requisitions")
    employment_type = models.CharField(max_length=16, choices=[("full_time", "Full time"), ("part_time", "Part time"), ("contract", "Contract"), ("intern", "Intern")], default="full_time")
    openings = models.PositiveSmallIntegerField(default=1)
    description = models.TextField(blank=True)
    requirements = models.TextField(blank=True)
    salary_min = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    salary_max = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default="INR")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    opened_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="recruit_req_tenant_code_uniq")]

    def __str__(self):
        return f"{self.code} · {self.title}"


class Candidate(TenantRecord):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100, blank=True)
    email = models.EmailField()
    phone = EncryptedTextField(blank=True, default="")
    current_title = models.CharField(max_length=160, blank=True)
    current_company = models.CharField(max_length=160, blank=True)
    source = models.CharField(max_length=80, blank=True)
    resume_key = models.CharField(max_length=500, blank=True, editable=False)
    resume_name = models.CharField(max_length=180, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_candidates")

    class Meta:
        ordering = ["last_name", "first_name"]
        constraints = [models.UniqueConstraint(fields=["tenant", "email"], name="recruit_candidate_tenant_email_uniq")]

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()


class Application(TenantRecord):
    class Stage(models.TextChoices):
        APPLIED = "applied", "Applied"
        SCREENING = "screening", "Screening"
        INTERVIEW = "interview", "Interview"
        ASSESSMENT = "assessment", "Assessment"
        OFFER = "offer", "Offer"
        HIRED = "hired", "Hired"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    requisition = models.ForeignKey(JobRequisition, on_delete=models.PROTECT, related_name="applications")
    candidate = models.ForeignKey(Candidate, on_delete=models.PROTECT, related_name="applications")
    stage = models.CharField(max_length=16, choices=Stage.choices, default=Stage.APPLIED)
    source = models.CharField(max_length=80, blank=True)
    applied_at = models.DateTimeField(auto_now_add=True)
    stage_changed_at = models.DateTimeField(auto_now=True)
    rejection_reason = models.CharField(max_length=500, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_applications")

    class Meta:
        ordering = ["-updated_at"]
        constraints = [models.UniqueConstraint(fields=["tenant", "requisition", "candidate"], name="recruit_application_unique_candidate_req")]


class Interview(TenantRecord):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="interviews")
    interviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recruitment_interviews")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    mode = models.CharField(max_length=20, choices=[("video", "Video"), ("phone", "Phone"), ("onsite", "Onsite")], default="video")
    location_or_link = models.CharField(max_length=400, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SCHEDULED)

    class Meta:
        ordering = ["starts_at"]


class InterviewFeedback(TenantRecord):
    class Recommendation(models.TextChoices):
        STRONG_YES = "strong_yes", "Strong yes"
        YES = "yes", "Yes"
        MAYBE = "maybe", "Maybe"
        NO = "no", "No"

    interview = models.ForeignKey(Interview, on_delete=models.CASCADE, related_name="feedback_entries")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="interview_feedback")
    rating = models.PositiveSmallIntegerField()
    recommendation = models.CharField(max_length=12, choices=Recommendation.choices)
    notes = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["interview", "author"], name="recruit_interview_feedback_once")]


class Offer(TenantRecord):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ISSUED = "issued", "Issued"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"
        EXPIRED = "expired", "Expired"

    application = models.OneToOneField(Application, on_delete=models.PROTECT, related_name="offer")
    annual_ctc = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="INR")
    joining_date = models.DateField()
    expires_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    letter_key = models.CharField(max_length=500, blank=True, editable=False)
    issued_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_offers")

