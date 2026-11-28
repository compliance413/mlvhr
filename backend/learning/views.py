from decimal import Decimal, InvalidOperation
from io import BytesIO
from uuid import uuid4

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db.models import Count, Q
from django.http import FileResponse
from django.utils import timezone
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Course, LearningAssignment
from .permissions import LearningPermission, LEARNING_ADMINS
from .serializers import CourseSerializer, LearningAssignmentSerializer


class CourseViewSet(viewsets.ModelViewSet):
    serializer_class = CourseSerializer
    permission_classes = [IsAuthenticated, LearningPermission]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        qs = Course.objects.filter(tenant=self.request.tenant).annotate(assignment_count=Count("assignments", distinct=True))
        if self.request.membership.role not in LEARNING_ADMINS:
            return qs.filter(active=True)
        return qs

    def create(self, request, *args, **kwargs):
        if request.membership.role not in LEARNING_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can create courses.")
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        if request.membership.role not in LEARNING_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can update courses.")
        return super().update(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant, created_by=self.request.user)


class LearningAssignmentViewSet(viewsets.ModelViewSet):
    serializer_class = LearningAssignmentSerializer
    permission_classes = [IsAuthenticated, LearningPermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = LearningAssignment.objects.filter(tenant=self.request.tenant).select_related("course", "employee", "assigned_by")
        if self.request.membership.role in LEARNING_ADMINS:
            return qs
        if self.request.membership.role == "employee":
            return qs.filter(employee__user=self.request.user)
        return qs.filter(employee__manager_id=self.request.employee_profile_id)

    def create(self, request, *args, **kwargs):
        if request.membership.role == "employee":
            raise PermissionDenied("Employees cannot assign courses.")
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        employee = serializer.validated_data["employee"]
        if self.request.membership.role == "manager" and employee.manager_id != self.request.employee_profile_id:
            raise PermissionDenied("Managers can assign learning only to direct reports.")
        serializer.save(tenant=self.request.tenant, assigned_by=self.request.user)

    def _can_update(self, assignment, request):
        if request.membership.role in LEARNING_ADMINS:
            return True
        if request.membership.role == "employee":
            return assignment.employee.user_id == request.user.id
        return assignment.employee.manager_id == request.employee_profile_id

    @action(detail=True, methods=["post"], url_path="start")
    def start(self, request, pk=None):
        assignment = self.get_object()
        if not self._can_update(assignment, request):
            raise PermissionDenied("This learning assignment is not yours to update.")
        if assignment.status in {LearningAssignment.Status.COMPLETED, LearningAssignment.Status.CANCELLED}:
            raise ValidationError({"detail": "This assignment can no longer be started."})
        assignment.status = LearningAssignment.Status.IN_PROGRESS
        assignment.started_at = assignment.started_at or timezone.now()
        assignment.save(update_fields=["status", "started_at", "updated_at"])
        return Response(self.get_serializer(assignment).data)

    @action(detail=True, methods=["post"], url_path="progress")
    def progress(self, request, pk=None):
        assignment = self.get_object()
        if not self._can_update(assignment, request):
            raise PermissionDenied("This learning assignment is not yours to update.")
        if assignment.status in {LearningAssignment.Status.COMPLETED, LearningAssignment.Status.CANCELLED}:
            raise ValidationError({"detail": "Completed or cancelled assignments cannot be updated."})
        try:
            value = int(request.data.get("progress"))
        except (TypeError, ValueError):
            raise ValidationError({"progress": "Enter a whole number from 0 to 99."})
        if value < 0 or value > 99:
            raise ValidationError({"progress": "Use the complete action to record 100 percent."})
        assignment.progress = value
        assignment.status = LearningAssignment.Status.IN_PROGRESS
        assignment.started_at = assignment.started_at or timezone.now()
        assignment.save(update_fields=["progress", "status", "started_at", "updated_at"])
        return Response(self.get_serializer(assignment).data)

    @action(detail=True, methods=["post"], url_path="complete")
    def complete(self, request, pk=None):
        assignment = self.get_object()
        if not self._can_update(assignment, request):
            raise PermissionDenied("This learning assignment is not yours to complete.")
        if assignment.status == LearningAssignment.Status.CANCELLED:
            raise ValidationError({"detail": "A cancelled assignment cannot be completed."})
        if assignment.status == LearningAssignment.Status.COMPLETED:
            raise ValidationError({"detail": "This assignment is already complete."})
        raw_score = request.data.get("score")
        score = None
        if raw_score not in (None, ""):
            try:
                score = Decimal(str(raw_score))
            except InvalidOperation:
                raise ValidationError({"score": "Enter a score from 0 to 100."})
            if not score.is_finite() or score < 0 or score > 100:
                raise ValidationError({"score": "Score must be between 0 and 100."})
        assignment.status = LearningAssignment.Status.COMPLETED
        assignment.progress = 100
        assignment.score = score
        assignment.started_at = assignment.started_at or timezone.now()
        assignment.completed_at = timezone.now()
        fields = ["status", "progress", "score", "started_at", "completed_at", "updated_at"]
        if assignment.course.certificate_awarded:
            assignment.certificate_key = generate_certificate(assignment)
            fields.append("certificate_key")
        assignment.save(update_fields=fields)
        return Response(self.get_serializer(assignment).data)

    @action(detail=True, methods=["get"], url_path="certificate")
    def certificate(self, request, pk=None):
        assignment = self.get_object()
        if not self._can_update(assignment, request):
            raise PermissionDenied("This certificate is not available to your account.")
        if assignment.status != LearningAssignment.Status.COMPLETED or not assignment.certificate_key:
            return Response({"detail": "A certificate is not available for this assignment."}, status=status.HTTP_404_NOT_FOUND)
        try:
            file_obj = default_storage.open(assignment.certificate_key, "rb")
        except FileNotFoundError:
            return Response({"detail": "The stored certificate is unavailable."}, status=status.HTTP_404_NOT_FOUND)
        filename = f"MLVHR-certificate-{assignment.employee.employee_number}-{assignment.course.code}.pdf"
        return FileResponse(file_obj, as_attachment=True, filename=filename, content_type="application/pdf")


def generate_certificate(assignment):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), rightMargin=40, leftMargin=40, topMargin=50, bottomMargin=50)
    styles = getSampleStyleSheet()
    elements = [
        Spacer(1, 35),
        Paragraph("Certificate of Completion", styles["Title"]),
        Spacer(1, 24),
        Paragraph("This certificate is presented to", styles["Heading2"]),
        Spacer(1, 12),
        Paragraph(assignment.employee.legal_name, styles["Title"]),
        Spacer(1, 12),
        Paragraph(f"for successfully completing {assignment.course.title}", styles["Heading2"]),
        Spacer(1, 18),
        Paragraph(f"Issued by {assignment.tenant.name} on {timezone.localdate():%d %B %Y}", styles["Normal"]),
    ]
    doc.build(elements)
    key = f"mlvhr/{assignment.tenant_id}/learning/certificates/{assignment.id}/{uuid4().hex}.pdf"
    return default_storage.save(key, ContentFile(buffer.getvalue()))
