from datetime import timedelta
from uuid import uuid4

from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from organization.models import Employee
from tenants.models import Membership
from .models import OnboardingCase, OnboardingDocument, OnboardingTask, OnboardingTemplate, OnboardingTemplateTask
from .permissions import OnboardingAdminPermission, OnboardingPermission, ONBOARDING_ADMINS
from .serializers import (
    OnboardingCaseSerializer, OnboardingDocumentSerializer, OnboardingTaskSerializer,
    OnboardingTemplateSerializer, OnboardingTemplateTaskSerializer,
)


class OnboardingTemplateViewSet(viewsets.ModelViewSet):
    serializer_class = OnboardingTemplateSerializer
    permission_classes = [IsAuthenticated, OnboardingAdminPermission]

    def get_queryset(self):
        return OnboardingTemplate.objects.filter(tenant=self.request.tenant).annotate(task_count=Count("tasks", distinct=True))

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant)


class OnboardingTemplateTaskViewSet(viewsets.ModelViewSet):
    serializer_class = OnboardingTemplateTaskSerializer
    permission_classes = [IsAuthenticated, OnboardingAdminPermission]

    def get_queryset(self):
        return OnboardingTemplateTask.objects.filter(tenant=self.request.tenant).select_related("template")

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant)


class OnboardingCaseViewSet(viewsets.ModelViewSet):
    serializer_class = OnboardingCaseSerializer
    permission_classes = [IsAuthenticated, OnboardingPermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = OnboardingCase.objects.filter(tenant=self.request.tenant).select_related("employee", "employee__user", "employee__manager", "template", "created_by").annotate(
            task_count=Count("tasks", distinct=True),
            completed_task_count=Count("tasks", filter=Q(tasks__status=OnboardingTask.Status.COMPLETED), distinct=True),
        )
        if self.request.membership.role in ONBOARDING_ADMINS:
            return qs
        if self.request.membership.role == Membership.Role.EMPLOYEE:
            return qs.filter(employee__user=self.request.user)
        return qs.filter(employee__manager_id=self.request.employee_profile_id)

    @transaction.atomic
    def perform_create(self, serializer):
        if self.request.membership.role not in ONBOARDING_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can start an onboarding case.")
        case = serializer.save(tenant=self.request.tenant, created_by=self.request.user)
        for template_task in case.template.tasks.all():
            assigned_to = None
            if template_task.assigned_role == OnboardingTemplateTask.AssignedRole.EMPLOYEE:
                assigned_to = case.employee.user
            elif template_task.assigned_role == OnboardingTemplateTask.AssignedRole.MANAGER and case.employee.manager:
                assigned_to = case.employee.manager.user
            elif template_task.assigned_role == OnboardingTemplateTask.AssignedRole.HR:
                assigned_to = self.request.user
            OnboardingTask.objects.create(
                tenant=case.tenant,
                onboarding_case=case,
                template_task=template_task,
                title=template_task.title,
                description=template_task.description,
                task_type=template_task.task_type,
                assigned_role=template_task.assigned_role,
                assigned_to=assigned_to,
                due_date=case.start_date + timedelta(days=template_task.due_offset_days),
                sort_order=template_task.sort_order,
            )


class OnboardingTaskViewSet(viewsets.ModelViewSet):
    serializer_class = OnboardingTaskSerializer
    permission_classes = [IsAuthenticated, OnboardingPermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = OnboardingTask.objects.filter(tenant=self.request.tenant).select_related("onboarding_case__employee", "assigned_to", "completed_by")
        if self.request.membership.role in ONBOARDING_ADMINS:
            return qs
        if self.request.membership.role == Membership.Role.EMPLOYEE:
            return qs.filter(onboarding_case__employee__user=self.request.user)
        return qs.filter(Q(onboarding_case__employee__manager_id=self.request.employee_profile_id) | Q(assigned_to=self.request.user)).distinct()

    def create(self, request, *args, **kwargs):
        if request.membership.role not in ONBOARDING_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can add onboarding tasks.")
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant)

    def _can_update_task(self, task, request):
        if request.membership.role in ONBOARDING_ADMINS:
            return True
        if task.assigned_to_id == request.user.id:
            return True
        if request.membership.role == Membership.Role.EMPLOYEE:
            return task.assigned_role == OnboardingTask.AssignedRole.EMPLOYEE and task.onboarding_case.employee.user_id == request.user.id
        if request.membership.role == Membership.Role.MANAGER:
            return task.onboarding_case.employee.manager_id == request.employee_profile_id
        return False

    def _set_task_status(self, request, complete):
        task = self.get_object()
        if not self._can_update_task(task, request):
            raise PermissionDenied("This task is assigned to another person.")
        if task.status == OnboardingTask.Status.COMPLETED and not complete:
            raise ValidationError({"detail": "Completed onboarding tasks cannot be reopened."})
        task.status = OnboardingTask.Status.COMPLETED if complete else OnboardingTask.Status.IN_PROGRESS
        task.completed_at = timezone.now() if complete else None
        task.completed_by = request.user if complete else None
        task.save(update_fields=["status", "completed_at", "completed_by", "updated_at"])
        case = task.onboarding_case
        if complete and not case.tasks.exclude(status=OnboardingTask.Status.COMPLETED).exists():
            case.status = OnboardingCase.Status.COMPLETED
            case.completed_at = timezone.now()
            case.save(update_fields=["status", "completed_at", "updated_at"])
        return Response(self.get_serializer(task).data)

    @action(detail=True, methods=["post"], url_path="start")
    def start(self, request, pk=None):
        if self.get_object().status == OnboardingTask.Status.COMPLETED:
            raise ValidationError({"detail": "This task is already complete."})
        return self._set_task_status(request, complete=False)

    @action(detail=True, methods=["post"], url_path="complete")
    def complete(self, request, pk=None):
        return self._set_task_status(request, complete=True)


class OnboardingDocumentViewSet(viewsets.ModelViewSet):
    serializer_class = OnboardingDocumentSerializer
    permission_classes = [IsAuthenticated, OnboardingPermission]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = OnboardingDocument.objects.filter(tenant=self.request.tenant).select_related("onboarding_case__employee", "uploaded_by", "reviewed_by")
        if self.request.membership.role in ONBOARDING_ADMINS:
            return qs
        if self.request.membership.role == Membership.Role.EMPLOYEE:
            return qs.filter(onboarding_case__employee__user=self.request.user)
        return qs.filter(onboarding_case__employee__manager_id=self.request.employee_profile_id)

    def create(self, request, *args, **kwargs):
        case_id = request.data.get("onboarding_case")
        case = OnboardingCase.objects.filter(tenant=request.tenant, pk=case_id).select_related("employee").first()
        if not case:
            raise ValidationError({"onboarding_case": "Choose an onboarding case in the selected company."})
        if request.membership.role not in ONBOARDING_ADMINS and not (request.membership.role == Membership.Role.EMPLOYEE and case.employee.user_id == request.user.id):
            raise PermissionDenied("Upload documents only to your own onboarding case or as an HR administrator.")
        uploaded = request.FILES.get("file")
        if not uploaded:
            raise ValidationError({"file": "Choose a document to upload."})
        suffix = uploaded.name.rsplit(".", 1)[-1].lower() if "." in uploaded.name else ""
        if suffix not in {"pdf", "png", "jpg", "jpeg", "docx"}:
            raise ValidationError({"file": "Upload a PDF, PNG, JPG, JPEG, or DOCX file."})
        if uploaded.size > 10 * 1024 * 1024:
            raise ValidationError({"file": "Documents must be 10 MB or smaller."})
        key = default_storage.save(f"mlvhr/{request.tenant.id}/onboarding/{case.id}/{uuid4().hex}.{suffix}", uploaded)
        document = OnboardingDocument.objects.create(
            tenant=request.tenant, onboarding_case=case,
            document_type=str(request.data.get("document_type", "other"))[:60],
            display_name=str(request.data.get("display_name", uploaded.name))[:180],
            storage_key=key, uploaded_by=request.user,
        )
        return Response(self.get_serializer(document).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="download")
    def download(self, request, pk=None):
        document = self.get_object()
        try:
            file_obj = default_storage.open(document.storage_key, "rb")
        except FileNotFoundError:
            return Response({"detail": "The stored onboarding document is unavailable."}, status=status.HTTP_404_NOT_FOUND)
        return FileResponse(file_obj, as_attachment=True, filename=document.display_name)

    @action(detail=True, methods=["post"], url_path="review")
    def review(self, request, pk=None):
        if request.membership.role not in ONBOARDING_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can review onboarding documents.")
        document = self.get_object()
        if document.status != OnboardingDocument.Status.PENDING:
            raise ValidationError({"detail": "This document has already been reviewed."})
        decision = request.data.get("decision")
        if decision not in {"accept", "reject"}:
            raise ValidationError({"decision": "Choose accept or reject."})
        document.status = OnboardingDocument.Status.ACCEPTED if decision == "accept" else OnboardingDocument.Status.REJECTED
        document.reviewed_by = request.user
        document.reviewed_at = timezone.now()
        document.review_note = str(request.data.get("review_note", ""))[:500]
        document.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_note", "updated_at"])
        return Response(self.get_serializer(document).data)
