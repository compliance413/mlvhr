from datetime import date, timedelta

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from organization.models import Employee
from .models import Announcement, Recognition, Survey, SurveyAnswer, SurveyQuestion, SurveyResponse
from .permissions import EngagementPermission, ENGAGEMENT_ADMINS
from .serializers import (
    AnnouncementSerializer, RecognitionSerializer, SurveyQuestionSerializer,
    SurveyResponseSerializer, SurveySerializer, respondent_key,
)


class AnnouncementViewSet(viewsets.ModelViewSet):
    serializer_class = AnnouncementSerializer
    permission_classes = [IsAuthenticated, EngagementPermission]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = Announcement.objects.filter(tenant=self.request.tenant).select_related("department", "author")
        if self.request.membership.role in ENGAGEMENT_ADMINS:
            return qs
        today = timezone.now()
        qs = qs.filter(status=Announcement.Status.PUBLISHED).filter(Q(starts_at__isnull=True) | Q(starts_at__lte=today)).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=today))
        if self.request.employee_profile_id:
            employee = Employee.objects.filter(pk=self.request.employee_profile_id).only("department_id").first()
            qs = qs.filter(Q(department__isnull=True) | Q(department_id=employee.department_id if employee else None))
        else:
            qs = qs.filter(department__isnull=True)
        return qs

    def create(self, request, *args, **kwargs):
        if request.membership.role not in ENGAGEMENT_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can create announcements.")
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        if request.membership.role not in ENGAGEMENT_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can edit announcements.")
        announcement = self.get_object()
        if announcement.status == Announcement.Status.ARCHIVED:
            raise ValidationError({"detail": "Archived announcements cannot be edited."})
        return super().update(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant, author=self.request.user)

    @action(detail=True, methods=["post"], url_path="publish")
    def publish(self, request, pk=None):
        if request.membership.role not in ENGAGEMENT_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can publish announcements.")
        item = self.get_object()
        if item.status == Announcement.Status.ARCHIVED:
            raise ValidationError({"detail": "An archived announcement cannot be published."})
        item.status = Announcement.Status.PUBLISHED
        item.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(item).data)

    @action(detail=True, methods=["post"], url_path="archive")
    def archive(self, request, pk=None):
        if request.membership.role not in ENGAGEMENT_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can archive announcements.")
        item = self.get_object()
        item.status = Announcement.Status.ARCHIVED
        item.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(item).data)


class SurveyViewSet(viewsets.ModelViewSet):
    serializer_class = SurveySerializer
    permission_classes = [IsAuthenticated, EngagementPermission]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = Survey.objects.filter(tenant=self.request.tenant).select_related("department", "created_by").prefetch_related("questions").annotate(
            question_count=Count("questions", distinct=True), response_count=Count("responses", distinct=True),
        )
        if self.request.membership.role in ENGAGEMENT_ADMINS:
            return qs
        now = timezone.now()
        qs = qs.filter(status=Survey.Status.ACTIVE).filter(Q(starts_at__isnull=True) | Q(starts_at__lte=now)).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))
        if self.request.employee_profile_id:
            employee = Employee.objects.filter(pk=self.request.employee_profile_id).only("department_id").first()
            qs = qs.filter(Q(department__isnull=True) | Q(department_id=employee.department_id if employee else None))
        else:
            qs = qs.filter(department__isnull=True)
        return qs

    def create(self, request, *args, **kwargs):
        if request.membership.role not in ENGAGEMENT_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can create surveys.")
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        if request.membership.role not in ENGAGEMENT_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can edit surveys.")
        survey = self.get_object()
        if survey.status != Survey.Status.DRAFT:
            raise ValidationError({"detail": "Only draft surveys can be edited."})
        return super().update(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant, created_by=self.request.user)

    @action(detail=True, methods=["post"], url_path="open")
    def open_survey(self, request, pk=None):
        if request.membership.role not in ENGAGEMENT_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can open surveys.")
        survey = self.get_object()
        if not survey.questions.exists():
            raise ValidationError({"detail": "Add at least one question before opening the survey."})
        survey.status = Survey.Status.ACTIVE
        survey.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(survey).data)

    @action(detail=True, methods=["post"], url_path="close")
    def close_survey(self, request, pk=None):
        if request.membership.role not in ENGAGEMENT_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can close surveys.")
        survey = self.get_object()
        survey.status = Survey.Status.CLOSED
        survey.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(survey).data)

    @action(detail=True, methods=["post"], url_path="respond")
    @transaction.atomic
    def respond(self, request, pk=None):
        survey = self.get_object()
        now = timezone.now()
        if survey.status != Survey.Status.ACTIVE or (survey.starts_at and survey.starts_at > now) or (survey.ends_at and survey.ends_at <= now):
            raise ValidationError({"detail": "This survey is not currently accepting responses."})
        answers = request.data.get("answers")
        if not isinstance(answers, dict):
            raise ValidationError({"answers": "Submit answers as a question ID to answer mapping."})
        questions = list(survey.questions.all())
        by_id = {str(question.id): question for question in questions}
        unknown = set(answers) - set(by_id)
        if unknown:
            raise ValidationError({"answers": "One or more question IDs do not belong to this survey."})
        cleaned = []
        for question in questions:
            answer = answers.get(str(question.id))
            if answer in (None, "", []):
                if question.required:
                    raise ValidationError({"answers": {str(question.id): "This question requires an answer."}})
                continue
            if question.question_type == SurveyQuestion.QuestionType.TEXT:
                if not isinstance(answer, str) or len(answer) > 5000:
                    raise ValidationError({"answers": {str(question.id): "Enter text up to 5,000 characters."}})
                answer = answer.strip()
                if question.required and not answer:
                    raise ValidationError({"answers": {str(question.id): "This question requires a non-empty answer."}})
            elif question.question_type == SurveyQuestion.QuestionType.RATING:
                if isinstance(answer, bool) or str(answer).strip() not in {"1", "2", "3", "4", "5"}:
                    raise ValidationError({"answers": {str(question.id): "Choose a whole-number rating from 1 to 5."}})
                answer = int(answer)
            elif question.question_type == SurveyQuestion.QuestionType.CHOICE:
                if answer not in question.options:
                    raise ValidationError({"answers": {str(question.id): "Choose one of the listed options."}})
            cleaned.append((question, answer))
        key = respondent_key(request)
        if SurveyResponse.objects.filter(survey=survey, respondent_key=key).exists():
            raise ValidationError({"detail": "You have already submitted a response to this survey."})
        response = SurveyResponse.objects.create(
            tenant=request.tenant, survey=survey,
            respondent=None if survey.anonymous else request.user,
            respondent_key=key,
        )
        SurveyAnswer.objects.bulk_create([
            SurveyAnswer(tenant=request.tenant, response=response, question=question, answer=answer)
            for question, answer in cleaned
        ])
        response = SurveyResponse.objects.prefetch_related("answers__question").get(pk=response.pk)
        return Response(SurveyResponseSerializer(response).data, status=status.HTTP_201_CREATED)


class SurveyQuestionViewSet(viewsets.ModelViewSet):
    serializer_class = SurveyQuestionSerializer
    permission_classes = [IsAuthenticated, EngagementPermission]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = SurveyQuestion.objects.filter(tenant=self.request.tenant).select_related("survey")
        if self.request.membership.role not in ENGAGEMENT_ADMINS:
            return qs.filter(survey__status=Survey.Status.ACTIVE)
        return qs

    def create(self, request, *args, **kwargs):
        if request.membership.role not in ENGAGEMENT_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can manage survey questions.")
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        if request.membership.role not in ENGAGEMENT_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can manage survey questions.")
        question = self.get_object()
        if question.survey.status != Survey.Status.DRAFT:
            raise ValidationError({"detail": "Questions on an active or closed survey cannot be edited."})
        return super().update(request, *args, **kwargs)

    def perform_create(self, serializer):
        if serializer.validated_data["survey"].status != Survey.Status.DRAFT:
            raise ValidationError({"survey": "Questions can be added only to a draft survey."})
        serializer.save(tenant=self.request.tenant)


class SurveyResponseViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = SurveyResponseSerializer
    permission_classes = [IsAuthenticated, EngagementPermission]

    def get_queryset(self):
        qs = SurveyResponse.objects.filter(tenant=self.request.tenant).select_related("survey").prefetch_related("answers__question")
        if self.request.membership.role in ENGAGEMENT_ADMINS:
            return qs
        return qs.filter(respondent_key=respondent_key(self.request))


class RecognitionViewSet(viewsets.ModelViewSet):
    serializer_class = RecognitionSerializer
    permission_classes = [IsAuthenticated, EngagementPermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = Recognition.objects.filter(tenant=self.request.tenant).select_related("recipient", "sent_by")
        if self.request.membership.role in ENGAGEMENT_ADMINS:
            return qs
        return qs.filter(Q(visibility=Recognition.Visibility.COMPANY) | Q(sent_by=self.request.user) | Q(recipient__user=self.request.user)).distinct()

    def perform_create(self, serializer):
        if not self.request.employee_profile_id:
            raise PermissionDenied("A linked employee profile is required to send recognition.")
        serializer.save(tenant=self.request.tenant, sent_by=self.request.user)


class CelebrationView(APIView):
    permission_classes = [IsAuthenticated, EngagementPermission]

    def get(self, request):
        today = timezone.localdate()
        horizon = today + timedelta(days=30)
        employees = Employee.objects.filter(tenant=request.tenant, status=Employee.Status.ACTIVE).select_related("department").only("id", "legal_name", "preferred_name", "hire_date", "date_of_birth", "department__name")
        events = []
        for employee in employees:
            for event_type, event_date in (("birthday", employee.date_of_birth), ("work_anniversary", employee.hire_date)):
                if not event_date:
                    continue
                month, day = event_date.month, event_date.day
                try:
                    occurrence = date(today.year, month, day)
                except ValueError:
                    occurrence = date(today.year, 2, 28)
                if occurrence < today:
                    try:
                        occurrence = date(today.year + 1, month, day)
                    except ValueError:
                        occurrence = date(today.year + 1, 2, 28)
                if today <= occurrence <= horizon:
                    years = occurrence.year - event_date.year if event_type == "work_anniversary" else None
                    if event_type == "work_anniversary" and years <= 0:
                        continue
                    events.append({
                        "employee_id": str(employee.id),
                        "employee_name": employee.preferred_name or employee.legal_name,
                        "department_name": employee.department.name if employee.department else "",
                        "event_type": event_type,
                        "event_date": occurrence.isoformat(),
                        "days_until": (occurrence - today).days,
                        "years": years,
                    })
        events.sort(key=lambda item: (item["event_date"], item["employee_name"], item["event_type"]))
        return Response(events)


class ColleagueView(APIView):
    permission_classes = [IsAuthenticated, EngagementPermission]

    def get(self, request):
        employees = Employee.objects.filter(tenant=request.tenant, status=Employee.Status.ACTIVE).exclude(
            pk=request.employee_profile_id
        ).select_related("department").only("id", "legal_name", "preferred_name", "department__name")
        return Response([{
            "id": str(employee.id),
            "name": employee.preferred_name or employee.legal_name,
            "department": employee.department.name if employee.department else "",
        } for employee in employees])
