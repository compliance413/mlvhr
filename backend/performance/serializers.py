from rest_framework import serializers

from organization.models import Employee
from tenants.models import Membership
from .models import FeedbackRequest, Goal, PeerFeedback, PerformanceCycle, PerformanceReview


class PerformanceCycleSerializer(serializers.ModelSerializer):
    review_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = PerformanceCycle
        fields = ["id", "tenant", "name", "start_date", "end_date", "self_review_due", "manager_review_due", "status", "created_by", "review_count", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "status", "created_by", "review_count", "created_at", "updated_at"]

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "Cycle end date must be on or after its start date."})
        return attrs


class GoalSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    employee_number = serializers.CharField(source="employee.employee_number", read_only=True)
    cycle_name = serializers.CharField(source="cycle.name", read_only=True)
    cycle_status = serializers.CharField(source="cycle.status", read_only=True)

    class Meta:
        model = Goal
        fields = ["id", "tenant", "cycle", "cycle_name", "cycle_status", "employee", "employee_name", "employee_number", "title", "description", "success_measure", "target_value", "progress", "weight", "due_date", "status", "created_by", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "created_by", "created_at", "updated_at"]

    def validate(self, attrs):
        tenant_id = self.context["request"].tenant.id
        employee = attrs.get("employee", getattr(self.instance, "employee", None))
        cycle = attrs.get("cycle", getattr(self.instance, "cycle", None))
        if employee and employee.tenant_id != tenant_id:
            raise serializers.ValidationError({"employee": "Choose an employee in the selected company."})
        if cycle and cycle.tenant_id != tenant_id:
            raise serializers.ValidationError({"cycle": "Choose a cycle in the selected company."})
        if attrs.get("progress", getattr(self.instance, "progress", 0)) > 100:
            raise serializers.ValidationError({"progress": "Goal progress must be between 0 and 100."})
        if attrs.get("weight", getattr(self.instance, "weight", 0)) > 100:
            raise serializers.ValidationError({"weight": "Goal weight must be between 0 and 100."})
        return attrs


class PerformanceReviewSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.legal_name", read_only=True)
    employee_number = serializers.CharField(source="employee.employee_number", read_only=True)
    cycle_name = serializers.CharField(source="cycle.name", read_only=True)
    reviewer_name = serializers.CharField(source="reviewer.full_name", read_only=True)

    class Meta:
        model = PerformanceReview
        fields = ["id", "tenant", "cycle", "cycle_name", "employee", "employee_name", "employee_number", "review_type", "reviewer", "reviewer_name", "self_reflection", "manager_feedback", "rating", "status", "submitted_at", "approved_by", "approved_at", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "cycle", "employee", "review_type", "reviewer", "status", "submitted_at", "approved_by", "approved_at", "created_at", "updated_at"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if request and request.membership.role == Membership.Role.EMPLOYEE and instance.review_type == PerformanceReview.ReviewType.MANAGER and instance.status != PerformanceReview.Status.APPROVED:
            data.pop("manager_feedback", None)
            data.pop("rating", None)
        return data

    def validate_rating(self, value):
        if value < 1 or value > 5:
            raise serializers.ValidationError("Rating must be between 1 and 5.")
        return value

    def validate(self, attrs):
        request = self.context["request"]
        employee = attrs.get("employee", getattr(self.instance, "employee", None))
        cycle = attrs.get("cycle", getattr(self.instance, "cycle", None))
        if employee and employee.tenant_id != request.tenant.id:
            raise serializers.ValidationError({"employee": "Choose an employee in the selected company."})
        if cycle and cycle.tenant_id != request.tenant.id:
            raise serializers.ValidationError({"cycle": "Choose a cycle in the selected company."})
        return attrs


class PeerFeedbackSerializer(serializers.ModelSerializer):
    class Meta:
        model = PeerFeedback
        fields = ["id", "rating", "strengths", "development_areas", "submitted_at"]
        read_only_fields = ["id", "rating", "strengths", "development_areas", "submitted_at"]


class FeedbackRequestSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="review.employee.legal_name", read_only=True)
    review_type = serializers.CharField(source="review.review_type", read_only=True)
    requested_from_label = serializers.SerializerMethodField()
    feedback = PeerFeedbackSerializer(read_only=True)

    class Meta:
        model = FeedbackRequest
        fields = ["id", "tenant", "review", "employee_name", "review_type", "requested_from", "requested_from_label", "requested_by", "due_date", "anonymous", "status", "submitted_at", "feedback", "created_at"]
        read_only_fields = ["id", "tenant", "requested_by", "status", "submitted_at", "created_at"]

    def get_requested_from_label(self, obj):
        return "Anonymous peer" if obj.anonymous else (obj.requested_from.full_name or obj.requested_from.email)

    def validate(self, attrs):
        request = self.context["request"]
        review = attrs.get("review")
        user = attrs.get("requested_from")
        if review and review.tenant_id != request.tenant.id:
            raise serializers.ValidationError({"review": "Choose a review in the selected company."})
        if user and not user.tenant_memberships.filter(tenant=request.tenant, status=Membership.Status.ACTIVE).exists():
            raise serializers.ValidationError({"requested_from": "Choose an active member of this company."})
        if review and user and review.employee.user_id == user.id:
            raise serializers.ValidationError({"requested_from": "The review subject cannot provide peer feedback on their own review."})
        if review and user and FeedbackRequest.objects.filter(review=review, requested_from=user).exists():
            raise serializers.ValidationError({"requested_from": "Peer feedback has already been requested from this member."})
        return attrs


class PeerFeedbackSubmissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PeerFeedback
        fields = ["rating", "strengths", "development_areas"]

    def validate_rating(self, value):
        if value is not None and (value < 1 or value > 5):
            raise serializers.ValidationError("Rating must be between 1 and 5.")
        return value
