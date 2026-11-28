from io import BytesIO
from uuid import uuid4

from django.core.files.storage import default_storage
from django.db.models import Count, Q
from django.http import FileResponse
from django.utils import timezone
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from tenants.models import Membership

from .models import Application, Candidate, Interview, InterviewFeedback, JobRequisition, Offer
from .permissions import RecruitmentAdminPermission, RecruitmentPermission, RECRUITMENT_ADMINS
from .serializers import (
    ApplicationSerializer, CandidateSerializer, InterviewFeedbackSerializer,
    InterviewSerializer, JobRequisitionSerializer, OfferSerializer,
)


class RecruitmentAdminViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, RecruitmentAdminPermission]


class JobRequisitionViewSet(RecruitmentAdminViewSet):
    permission_classes = [IsAuthenticated, RecruitmentPermission]
    serializer_class = JobRequisitionSerializer

    def get_queryset(self):
        qs = JobRequisition.objects.filter(tenant=self.request.tenant).annotate(application_count=Count("applications", distinct=True)).select_related("department", "location", "hiring_manager", "owner")
        if self.request.membership.role not in RECRUITMENT_ADMINS:
            return qs.filter(hiring_manager_id=self.request.employee_profile_id)
        return qs

    def perform_create(self, serializer):
        requisition = serializer.save(tenant=self.request.tenant, owner=self.request.user)
        if requisition.status == JobRequisition.Status.OPEN:
            requisition.opened_at = timezone.now()
            requisition.save(update_fields=["opened_at", "updated_at"])

    def create(self, request, *args, **kwargs):
        if request.membership.role not in RECRUITMENT_ADMINS:
            raise PermissionDenied("Recruiters or HR Admin can create requisitions.")
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        if request.membership.role not in RECRUITMENT_ADMINS:
            raise PermissionDenied("Recruiters or HR Admin can update requisitions.")
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        if request.membership.role not in RECRUITMENT_ADMINS:
            raise PermissionDenied("Recruiters or HR Admin can remove requisitions.")
        return super().destroy(request, *args, **kwargs)

    def perform_update(self, serializer):
        old_status = serializer.instance.status
        requisition = serializer.save()
        fields = []
        if requisition.status == JobRequisition.Status.OPEN and not requisition.opened_at:
            requisition.opened_at = timezone.now(); fields.append("opened_at")
        if requisition.status in {JobRequisition.Status.CLOSED, JobRequisition.Status.CANCELLED} and not requisition.closed_at:
            requisition.closed_at = timezone.now(); fields.append("closed_at")
        if old_status in {JobRequisition.Status.CLOSED, JobRequisition.Status.CANCELLED} and requisition.status == JobRequisition.Status.OPEN:
            requisition.closed_at = None; fields.append("closed_at")
        if fields: requisition.save(update_fields=[*fields, "updated_at"])


class CandidateViewSet(RecruitmentAdminViewSet):
    serializer_class = CandidateSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        return Candidate.objects.filter(tenant=self.request.tenant).select_related("created_by")

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant, created_by=self.request.user)

    def perform_destroy(self, instance):
        if instance.resume_key:
            default_storage.delete(instance.resume_key)
        instance.delete()

    @action(detail=True, methods=["get", "post"], url_path="resume", parser_classes=[MultiPartParser, FormParser])
    def upload_resume(self, request, pk=None):
        candidate = self.get_object()
        if request.method == "GET":
            if not candidate.resume_key:
                return Response({"detail": "No resume has been uploaded for this candidate."}, status=status.HTTP_404_NOT_FOUND)
            try:
                file_obj = default_storage.open(candidate.resume_key, "rb")
            except FileNotFoundError:
                return Response({"detail": "The stored resume is unavailable."}, status=status.HTTP_404_NOT_FOUND)
            return FileResponse(file_obj, as_attachment=True, filename=candidate.resume_name)
        uploaded = request.FILES.get("file")
        if not uploaded:
            raise ValidationError({"file": "Choose a resume file to upload."})
        suffix = uploaded.name.rsplit(".", 1)[-1].lower() if "." in uploaded.name else ""
        if suffix not in {"pdf", "doc", "docx"}:
            raise ValidationError({"file": "Upload a PDF, DOC, or DOCX resume."})
        if uploaded.size > 10 * 1024 * 1024:
            raise ValidationError({"file": "Resume files must be 10 MB or smaller."})
        if candidate.resume_key:
            default_storage.delete(candidate.resume_key)
        key = default_storage.save(f"mlvhr/{request.tenant.id}/recruitment/resumes/{candidate.id}/{uuid4().hex}.{suffix}", uploaded)
        candidate.resume_key = key
        candidate.resume_name = uploaded.name[:180]
        candidate.save(update_fields=["resume_key", "resume_name", "updated_at"])
        return Response(self.get_serializer(candidate).data)

class ApplicationViewSet(RecruitmentAdminViewSet):
    permission_classes = [IsAuthenticated, RecruitmentPermission]
    serializer_class = ApplicationSerializer

    def get_queryset(self):
        qs = Application.objects.filter(tenant=self.request.tenant).select_related("candidate", "requisition", "created_by")
        if self.request.membership.role not in RECRUITMENT_ADMINS:
            return qs.filter(interviews__interviewer=self.request.user).distinct()
        return qs

    def perform_create(self, serializer):
        requisition = serializer.validated_data["requisition"]
        if requisition.status != JobRequisition.Status.OPEN:
            raise ValidationError({"requisition": "Applications can only be added to an open requisition."})
        serializer.save(tenant=self.request.tenant, created_by=self.request.user)

    def create(self, request, *args, **kwargs):
        if request.membership.role not in RECRUITMENT_ADMINS:
            raise PermissionDenied("Recruiters or HR Admin can create applications.")
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        if request.membership.role not in RECRUITMENT_ADMINS:
            raise PermissionDenied("Recruiters or HR Admin can update the candidate pipeline.")
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        if request.membership.role not in RECRUITMENT_ADMINS:
            raise PermissionDenied("Recruiters or HR Admin can remove applications.")
        return super().destroy(request, *args, **kwargs)


class InterviewViewSet(viewsets.ModelViewSet):
    serializer_class = InterviewSerializer
    permission_classes = [IsAuthenticated, RecruitmentPermission]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        qs = Interview.objects.filter(tenant=self.request.tenant).select_related("application__candidate", "application__requisition", "interviewer")
        if self.request.membership.role not in RECRUITMENT_ADMINS:
            return qs.filter(interviewer=self.request.user)
        return qs

    def create(self, request, *args, **kwargs):
        if request.membership.role not in RECRUITMENT_ADMINS:
            raise PermissionDenied("Recruiters or HR Admin can schedule interviews.")
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant)

    @action(detail=True, methods=["get", "post"], url_path="feedback")
    def feedback(self, request, pk=None):
        interview = self.get_object()
        if request.method == "GET":
            feedback = interview.feedback_entries.select_related("author")
            if request.membership.role not in RECRUITMENT_ADMINS:
                feedback = feedback.filter(author=request.user)
            return Response(InterviewFeedbackSerializer(feedback, many=True).data)
        if request.membership.role not in RECRUITMENT_ADMINS and interview.interviewer_id != request.user.id:
            raise PermissionDenied("Only the assigned interviewer can submit feedback.")
        serializer = InterviewFeedbackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item, created = InterviewFeedback.objects.get_or_create(
            tenant=request.tenant, interview=interview, author=request.user,
            defaults=serializer.validated_data,
        )
        if not created:
            raise ValidationError({"detail": "You have already submitted feedback for this interview."})
        interview.status = Interview.Status.COMPLETED
        interview.save(update_fields=["status", "updated_at"])
        return Response(InterviewFeedbackSerializer(item).data, status=status.HTTP_201_CREATED)


class OfferViewSet(RecruitmentAdminViewSet):
    serializer_class = OfferSerializer

    def get_queryset(self):
        qs = Offer.objects.filter(tenant=self.request.tenant).select_related("application__candidate", "application__requisition", "created_by")
        if self.request.membership.role not in RECRUITMENT_ADMINS:
            return qs.filter(application__interviews__interviewer=self.request.user).distinct()
        return qs

    def perform_create(self, serializer):
        application = serializer.validated_data["application"]
        if application.stage in {Application.Stage.REJECTED, Application.Stage.WITHDRAWN, Application.Stage.HIRED}:
            raise ValidationError({"application": "This application cannot receive an offer in its current stage."})
        offer = serializer.save(tenant=self.request.tenant, created_by=self.request.user)
        application.stage = Application.Stage.OFFER
        application.save(update_fields=["stage", "stage_changed_at", "updated_at"])

    @action(detail=True, methods=["post"], url_path="issue")
    def issue(self, request, pk=None):
        offer = self.get_object()
        if offer.status != Offer.Status.DRAFT:
            raise ValidationError({"detail": "Only a draft offer can be issued."})
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, title="MLVHR Offer Letter")
        styles = getSampleStyleSheet()
        candidate = offer.application.candidate
        requisition = offer.application.requisition
        paragraphs = [
            Paragraph(f"Offer of Employment · {request.tenant.name}", styles["Title"]),
            Spacer(1, 18),
            Paragraph(f"Dear {candidate.full_name},", styles["Normal"]),
            Spacer(1, 10),
            Paragraph(f"We are pleased to offer you the position of {requisition.title}. Your annual compensation is {offer.currency} {offer.annual_ctc:,.2f}. Your proposed joining date is {offer.joining_date:%d %B %Y}.", styles["BodyText"]),
            Spacer(1, 12),
            Paragraph(f"Please respond by {offer.expires_on:%d %B %Y}. This offer is subject to verification and completion of the company's joining formalities.", styles["BodyText"]) if offer.expires_on else Paragraph("This offer is subject to verification and completion of the company's joining formalities.", styles["BodyText"]),
            Spacer(1, 24), Paragraph(f"For {request.tenant.name}", styles["Normal"]),
        ]
        doc.build(paragraphs)
        key = default_storage.save(f"mlvhr/{request.tenant.id}/recruitment/offers/{offer.id}/{uuid4().hex}.pdf", BytesIO(buffer.getvalue()))
        offer.letter_key = key
        offer.status = Offer.Status.ISSUED
        offer.issued_at = timezone.now()
        offer.save(update_fields=["letter_key", "status", "issued_at", "updated_at"])
        return Response(self.get_serializer(offer).data)
    @action(detail=True, methods=["get"], url_path="letter")
    def letter(self, request, pk=None):
        offer = self.get_object()
        if not offer.letter_key:
            return Response({"detail": "The offer letter has not been issued."}, status=status.HTTP_404_NOT_FOUND)
        try:
            file_obj = default_storage.open(offer.letter_key, "rb")
        except FileNotFoundError:
            return Response({"detail": "The stored offer letter is unavailable."}, status=status.HTTP_404_NOT_FOUND)
        return FileResponse(file_obj, as_attachment=True, filename=f"MLVHR-offer-{offer.application.candidate.id}.pdf", content_type="application/pdf")

    @action(detail=True, methods=["post"], url_path="decision")
    def decision(self, request, pk=None):
        offer = self.get_object()
        if offer.status != Offer.Status.ISSUED:
            raise ValidationError({"detail": "Only an issued offer can be updated."})
        decision = request.data.get("decision")
        statuses = {"accept": Offer.Status.ACCEPTED, "reject": Offer.Status.REJECTED, "withdraw": Offer.Status.WITHDRAWN}
        if decision not in statuses:
            raise ValidationError({"decision": "Choose accept, reject, or withdraw."})
        offer.status = statuses[decision]
        offer.save(update_fields=["status", "updated_at"])
        if decision == "accept":
            offer.application.stage = Application.Stage.HIRED
            offer.application.save(update_fields=["stage", "stage_changed_at", "updated_at"])
        return Response(self.get_serializer(offer).data)


class RecruitmentInterviewersView(APIView):
    permission_classes = [IsAuthenticated, RecruitmentPermission]

    def get(self, request):
        roles = [Membership.Role.HR_ADMIN, Membership.Role.RECRUITER, Membership.Role.MANAGER]
        memberships = Membership.objects.filter(tenant=request.tenant, status=Membership.Status.ACTIVE, role__in=roles).select_related("user").order_by("user__full_name", "user__email")
        return Response([{"id": str(item.user_id), "full_name": item.user.full_name or item.user.email, "email": item.user.email, "role": item.role} for item in memberships])
