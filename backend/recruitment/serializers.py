from rest_framework import serializers

from organization.models import Department, Employee, Location
from .models import Application, Candidate, Interview, InterviewFeedback, JobRequisition, Offer


class JobRequisitionSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True)
    location_name = serializers.CharField(source="location.name", read_only=True)
    hiring_manager_name = serializers.CharField(source="hiring_manager.legal_name", read_only=True)
    owner_name = serializers.CharField(source="owner.full_name", read_only=True)
    application_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = JobRequisition
        fields = ["id", "tenant", "code", "title", "department", "department_name", "location", "location_name", "hiring_manager", "hiring_manager_name", "owner", "owner_name", "employment_type", "openings", "description", "requirements", "salary_min", "salary_max", "currency", "status", "opened_at", "closed_at", "application_count", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "owner", "opened_at", "closed_at", "application_count", "created_at", "updated_at"]

    def validate_code(self, value):
        return value.strip().upper()

    def validate(self, attrs):
        request = self.context["request"]
        for key, model in (("department", Department), ("location", Location), ("hiring_manager", Employee)):
            obj = attrs.get(key)
            if obj and obj.tenant_id != request.tenant.id:
                raise serializers.ValidationError({key: "Choose a record in the selected company."})
        low = attrs.get("salary_min", getattr(self.instance, "salary_min", None))
        high = attrs.get("salary_max", getattr(self.instance, "salary_max", None))
        if low is not None and high is not None and low > high:
            raise serializers.ValidationError({"salary_max": "Salary maximum must be at least the minimum."})
        return attrs


class CandidateSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = Candidate
        fields = ["id", "tenant", "first_name", "last_name", "full_name", "email", "phone", "current_title", "current_company", "source", "resume_name", "created_by", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "resume_name", "created_by", "created_at", "updated_at"]

    def validate_email(self, value):
        return value.strip().lower()


class ApplicationSerializer(serializers.ModelSerializer):
    candidate_name = serializers.CharField(source="candidate.full_name", read_only=True)
    candidate_email = serializers.EmailField(source="candidate.email", read_only=True)
    requisition_code = serializers.CharField(source="requisition.code", read_only=True)
    requisition_title = serializers.CharField(source="requisition.title", read_only=True)

    class Meta:
        model = Application
        fields = ["id", "tenant", "requisition", "requisition_code", "requisition_title", "candidate", "candidate_name", "candidate_email", "stage", "source", "applied_at", "stage_changed_at", "rejection_reason", "created_by", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "stage_changed_at", "created_by", "created_at", "updated_at"]

    def validate(self, attrs):
        tenant_id = self.context["request"].tenant.id
        for field in ("candidate", "requisition"):
            obj = attrs.get(field)
            if obj and obj.tenant_id != tenant_id:
                raise serializers.ValidationError({field: "Choose a record in the selected company."})
        requisition = attrs.get("requisition", getattr(self.instance, "requisition", None))
        candidate = attrs.get("candidate", getattr(self.instance, "candidate", None))
        if requisition and candidate:
            duplicate = Application.objects.filter(tenant_id=tenant_id, requisition=requisition, candidate=candidate)
            if self.instance:
                duplicate = duplicate.exclude(pk=self.instance.pk)
            if duplicate.exists():
                raise serializers.ValidationError({"candidate": "This candidate already has an application for the requisition."})
        return attrs


class InterviewFeedbackSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source="author.full_name", read_only=True)

    class Meta:
        model = InterviewFeedback
        fields = ["id", "interview", "author", "author_name", "rating", "recommendation", "notes", "created_at"]
        read_only_fields = ["id", "interview", "author", "author_name", "created_at"]

    def validate_rating(self, value):
        if value < 1 or value > 5:
            raise serializers.ValidationError("Rating must be between 1 and 5.")
        return value


class InterviewSerializer(serializers.ModelSerializer):
    candidate_name = serializers.CharField(source="application.candidate.full_name", read_only=True)
    requisition_title = serializers.CharField(source="application.requisition.title", read_only=True)
    interviewer_name = serializers.CharField(source="interviewer.full_name", read_only=True)

    class Meta:
        model = Interview
        fields = ["id", "tenant", "application", "candidate_name", "requisition_title", "interviewer", "interviewer_name", "starts_at", "ends_at", "mode", "location_or_link", "status", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "created_at", "updated_at"]

    def validate(self, attrs):
        if attrs.get("ends_at", getattr(self.instance, "ends_at", None)) <= attrs.get("starts_at", getattr(self.instance, "starts_at", None)):
            raise serializers.ValidationError({"ends_at": "Interview end must be after its start."})
        application = attrs.get("application")
        if application and application.tenant_id != self.context["request"].tenant.id:
            raise serializers.ValidationError({"application": "Choose an application in the selected company."})
        interviewer = attrs.get("interviewer")
        if interviewer and not interviewer.tenant_memberships.filter(tenant=self.context["request"].tenant, status="active").exists():
            raise serializers.ValidationError({"interviewer": "Interviewer must be an active member of this company."})
        return attrs


class OfferSerializer(serializers.ModelSerializer):
    candidate_name = serializers.CharField(source="application.candidate.full_name", read_only=True)
    candidate_email = serializers.EmailField(source="application.candidate.email", read_only=True)
    requisition_title = serializers.CharField(source="application.requisition.title", read_only=True)
    has_letter = serializers.SerializerMethodField()

    class Meta:
        model = Offer
        fields = ["id", "tenant", "application", "candidate_name", "candidate_email", "requisition_title", "annual_ctc", "currency", "joining_date", "expires_on", "status", "has_letter", "issued_at", "created_by", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "status", "has_letter", "issued_at", "created_by", "created_at", "updated_at"]

    def get_has_letter(self, obj):
        return bool(obj.letter_key)

    def validate_application(self, value):
        if value.tenant_id != self.context["request"].tenant.id:
            raise serializers.ValidationError("Choose an application in the selected company.")
        return value

    def validate(self, attrs):
        expiry = attrs.get("expires_on")
        joining = attrs.get("joining_date")
        if expiry and joining and expiry > joining:
            raise serializers.ValidationError({"expires_on": "Offer expiry cannot be after the joining date."})
        return attrs
