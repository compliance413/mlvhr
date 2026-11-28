from rest_framework import serializers

from organization.models import Employee
from .models import Announcement, Recognition, Survey, SurveyAnswer, SurveyQuestion, SurveyResponse


class AnnouncementSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True)
    author_name = serializers.CharField(source="author.full_name", read_only=True)

    class Meta:
        model = Announcement
        fields = ["id", "tenant", "title", "body", "department", "department_name", "starts_at", "ends_at", "pinned", "status", "author", "author_name", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "status", "author", "author_name", "created_at", "updated_at"]

    def validate(self, attrs):
        department = attrs.get("department")
        if department and department.tenant_id != self.context["request"].tenant.id:
            raise serializers.ValidationError({"department": "Choose a department in the selected company."})
        starts = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        ends = attrs.get("ends_at", getattr(self.instance, "ends_at", None))
        if starts and ends and ends <= starts:
            raise serializers.ValidationError({"ends_at": "Announcement end time must be after its start time."})
        return attrs


class SurveyQuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = SurveyQuestion
        fields = ["id", "tenant", "survey", "prompt", "question_type", "options", "required", "sort_order", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "created_at", "updated_at"]

    def validate_survey(self, value):
        if value.tenant_id != self.context["request"].tenant.id:
            raise serializers.ValidationError("Choose a survey in the selected company.")
        return value

    def validate(self, attrs):
        kind = attrs.get("question_type", getattr(self.instance, "question_type", SurveyQuestion.QuestionType.TEXT))
        options = attrs.get("options", getattr(self.instance, "options", []))
        if not isinstance(options, list) or any(not isinstance(item, str) or not item.strip() for item in options):
            raise serializers.ValidationError({"options": "Options must be a list of non-empty text values."})
        if kind == SurveyQuestion.QuestionType.CHOICE and len(options) < 2:
            raise serializers.ValidationError({"options": "Single-choice questions need at least two options."})
        if kind != SurveyQuestion.QuestionType.CHOICE and options:
            raise serializers.ValidationError({"options": "Options apply only to single-choice questions."})
        return attrs


class SurveySerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True)
    questions = SurveyQuestionSerializer(many=True, read_only=True)
    question_count = serializers.IntegerField(read_only=True)
    response_count = serializers.IntegerField(read_only=True)
    has_responded = serializers.SerializerMethodField()

    class Meta:
        model = Survey
        fields = ["id", "tenant", "title", "description", "department", "department_name", "anonymous", "starts_at", "ends_at", "status", "created_by", "questions", "question_count", "response_count", "has_responded", "created_at", "updated_at"]
        read_only_fields = ["id", "tenant", "status", "created_by", "questions", "question_count", "response_count", "has_responded", "created_at", "updated_at"]

    def get_has_responded(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return False
        return obj.responses.filter(respondent_key=respondent_key(request)).exists()

    def validate(self, attrs):
        department = attrs.get("department")
        if department and department.tenant_id != self.context["request"].tenant.id:
            raise serializers.ValidationError({"department": "Choose a department in the selected company."})
        starts = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        ends = attrs.get("ends_at", getattr(self.instance, "ends_at", None))
        if starts and ends and ends <= starts:
            raise serializers.ValidationError({"ends_at": "Survey end time must be after its start time."})
        return attrs


class SurveyAnswerSerializer(serializers.ModelSerializer):
    question_prompt = serializers.CharField(source="question.prompt", read_only=True)

    class Meta:
        model = SurveyAnswer
        fields = ["question", "question_prompt", "answer"]


class SurveyResponseSerializer(serializers.ModelSerializer):
    survey_title = serializers.CharField(source="survey.title", read_only=True)
    answers = SurveyAnswerSerializer(many=True, read_only=True)

    class Meta:
        model = SurveyResponse
        fields = ["id", "survey", "survey_title", "answers", "submitted_at"]
        read_only_fields = ["id", "survey", "survey_title", "answers", "submitted_at"]


class RecognitionSerializer(serializers.ModelSerializer):
    recipient_name = serializers.CharField(source="recipient.legal_name", read_only=True)
    recipient_number = serializers.CharField(source="recipient.employee_number", read_only=True)
    sender_name = serializers.CharField(source="sent_by.full_name", read_only=True)

    class Meta:
        model = Recognition
        fields = ["id", "tenant", "recipient", "recipient_name", "recipient_number", "sent_by", "sender_name", "badge", "message", "visibility", "created_at"]
        read_only_fields = ["id", "tenant", "sent_by", "sender_name", "created_at"]

    def validate_recipient(self, value):
        if value.tenant_id != self.context["request"].tenant.id:
            raise serializers.ValidationError("Choose an employee in the selected company.")
        if value.status != Employee.Status.ACTIVE:
            raise serializers.ValidationError("Choose an active employee.")
        if value.user_id == self.context["request"].user.id:
            raise serializers.ValidationError("Send recognition to another employee.")
        return value


def respondent_key(request):
    import hashlib
    from django.conf import settings
    return hashlib.sha256(f"{settings.SECRET_KEY}:{request.tenant.id}:{request.user.id}".encode()).hexdigest()
