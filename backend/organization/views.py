from datetime import timedelta
from uuid import uuid4

from django.core.files.storage import default_storage
from django.db import transaction
from django.http import FileResponse
from django.utils import timezone, dateparse
from rest_framework import status, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.generics import get_object_or_404
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.decorators import action
from rest_framework.views import APIView

from tenants.models import Membership
from .models import Department, Designation, Employee, EmployeeDocument, EmployeeProfileChangeRequest, EmploymentHistory, Location
from .permissions import ADMIN_ROLES, EmployeeRecordPermission, TenantAdminWritePermission, TenantOrganizationPermission
from .serializers import (
    DepartmentSerializer, DesignationSerializer, EmployeeDocumentSerializer, EmployeeProfileChangeRequestSerializer,
    EmployeeSerializer, EmploymentHistorySerializer, LocationSerializer,
)


class TenantScopedViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, TenantAdminWritePermission]
    tenant_field = "tenant"

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant)


class DepartmentViewSet(TenantScopedViewSet):
    serializer_class = DepartmentSerializer

    def get_queryset(self):
        return Department.objects.filter(tenant=self.request.tenant).select_related("parent")


class LocationViewSet(TenantScopedViewSet):
    serializer_class = LocationSerializer

    def get_queryset(self):
        return Location.objects.filter(tenant=self.request.tenant)


class DesignationViewSet(TenantScopedViewSet):
    serializer_class = DesignationSerializer

    def get_queryset(self):
        return Designation.objects.filter(tenant=self.request.tenant)


class EmployeeViewSet(viewsets.ModelViewSet):
    serializer_class = EmployeeSerializer
    permission_classes = [IsAuthenticated, EmployeeRecordPermission]

    def get_queryset(self):
        return self.get_queryset_for_request(self.request)

    def get_queryset_for_request(self, request):
        qs = Employee.objects.filter(tenant=request.tenant).select_related(
            "user", "department", "designation", "location", "manager"
        )
        role = request.membership.role
        if role in ADMIN_ROLES:
            return qs
        if role == Membership.Role.MANAGER:
            return qs.filter(models_q_manager_or_self(request.employee_profile_id))
        if role == Membership.Role.EMPLOYEE:
            return qs.filter(user=request.user)
        return qs.none()

    @transaction.atomic
    def perform_create(self, serializer):
        employee = serializer.save(tenant=self.request.tenant)
        self._record_employment_snapshot(employee, effective_from=employee.hire_date, reason="Initial hire")

    @transaction.atomic
    def perform_update(self, serializer):
        old = self.get_object()
        tracked = ("department_id", "designation_id", "manager_id", "employment_type")
        before = {key: getattr(old, key) for key in tracked}
        employee = serializer.save()
        if any(before[key] != getattr(employee, key) for key in tracked):
            today = timezone.localdate()
            current = employee.employment_history.filter(effective_to__isnull=True).order_by("-effective_from").first()
            if current and current.effective_from < today:
                current.effective_to = today - timedelta(days=1)
                current.save(update_fields=["effective_to", "updated_at"])
                self._record_employment_snapshot(employee, effective_from=today, reason="Organization assignment updated")
            else:
                self._record_employment_snapshot(employee, effective_from=today, reason="Organization assignment updated", replace=current)

    def _record_employment_snapshot(self, employee, effective_from, reason, replace=None):
        values = {
            "tenant": self.request.tenant,
            "employee": employee,
            "effective_from": effective_from,
            "department_name": employee.department.name if employee.department else "",
            "designation_title": employee.designation.title if employee.designation else "",
            "manager_name": employee.manager.legal_name if employee.manager else "",
            "employment_type": employee.employment_type,
            "reason": reason,
        }
        if replace:
            for key, value in values.items():
                if key not in {"tenant", "employee"}:
                    setattr(replace, key, value)
            replace.save()
        else:
            EmploymentHistory.objects.create(**values)

    @action(detail=True, methods=["get"], url_path="history")
    def history(self, request, pk=None):
        employee = self.get_object()
        return Response(EmploymentHistorySerializer(employee.employment_history.all(), many=True).data)


class EmployeeProfileChangeRequestViewSet(viewsets.ModelViewSet):
    serializer_class = EmployeeProfileChangeRequestSerializer
    permission_classes = [IsAuthenticated, TenantOrganizationPermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = EmployeeProfileChangeRequest.objects.filter(tenant=self.request.tenant).select_related("employee", "reviewed_by")
        if self.request.membership.role in ADMIN_ROLES:
            return qs
        if self.request.membership.role not in ADMIN_ROLES:
            return qs.filter(employee__user=self.request.user)
        return qs.none()

    def create(self, request, *args, **kwargs):
        employee = Employee.objects.filter(tenant=request.tenant, user=request.user).first()
        if not employee:
            raise PermissionDenied("No employee profile is linked to this account.")
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        instance = serializer.save(tenant=request.tenant, employee=employee)
        return Response(self.get_serializer(instance).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="decide")
    def decide(self, request, pk=None):
        if request.membership.role not in ADMIN_ROLES:
            raise PermissionDenied("Only HR Admin or Payroll Admin can review profile changes.")
        change = self.get_object()
        if change.status != EmployeeProfileChangeRequest.Status.PENDING:
            return Response({"detail": "This request has already been reviewed."}, status=status.HTTP_400_BAD_REQUEST)
        decision = request.data.get("decision")
        if decision not in {"approve", "reject"}:
            return Response({"decision": ["Choose approve or reject."]}, status=status.HTTP_400_BAD_REQUEST)
        note = str(request.data.get("review_note", ""))[:500]
        if decision == "approve":
            changes = dict(change.requested_changes)
            if changes.get("date_of_birth"):
                changes["date_of_birth"] = dateparse.parse_date(changes["date_of_birth"])
            for field, value in changes.items():
                setattr(change.employee, field, value)
            change.employee.save(update_fields=[*changes.keys(), "updated_at"])
            change.status = EmployeeProfileChangeRequest.Status.APPROVED
        else:
            change.status = EmployeeProfileChangeRequest.Status.REJECTED
        change.reviewed_by = request.user
        change.reviewed_at = timezone.now()
        change.review_note = note
        change.save(update_fields=["status", "reviewed_by", "reviewed_at", "review_note", "updated_at"])
        return Response(self.get_serializer(change).data)

def models_q_manager_or_self(employee_id):
    from django.db.models import Q
    if employee_id is None:
        return Q(pk__in=[])
    return Q(manager_id=employee_id) | Q(pk=employee_id)


class EmployeeDocumentListCreateView(APIView):
    permission_classes = [IsAuthenticated, TenantOrganizationPermission]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def _employee(self, request, employee_pk):
        return get_object_or_404(EmployeeViewSet().get_queryset_for_request(request), pk=employee_pk)

    def get(self, request, employee_pk):
        employee = self._employee(request, employee_pk)
        documents = employee.documents.select_related("uploaded_by")
        if request.membership.role not in ADMIN_ROLES:
            if request.membership.role == Membership.Role.EMPLOYEE:
                documents = documents.filter(visibility=EmployeeDocument.Visibility.EMPLOYEE)
            else:
                documents = documents.none()
        return Response(EmployeeDocumentSerializer(documents, many=True).data)

    def post(self, request, employee_pk):
        employee = self._employee(request, employee_pk)
        is_self = request.membership.role == "employee" and employee.user_id == request.user.id
        if request.membership.role not in ADMIN_ROLES and not is_self:
            raise PermissionDenied("Upload documents only to your own profile or as a company administrator.")
        serializer = EmployeeDocumentSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        uploaded_file = serializer.validated_data.pop("file")
        suffix = uploaded_file.name.rsplit(".", 1)[-1].lower()
        key = f"mlvhr/{request.tenant.id}/employees/{employee.id}/{uuid4().hex}.{suffix}"
        saved_key = default_storage.save(key, uploaded_file)
        document = EmployeeDocument.objects.create(
            tenant=request.tenant, employee=employee, uploaded_by=request.user,
            storage_key=saved_key,
            visibility=EmployeeDocument.Visibility.EMPLOYEE if is_self else serializer.validated_data.pop("visibility", EmployeeDocument.Visibility.HR_ONLY),
            **serializer.validated_data,
        )
        return Response(EmployeeDocumentSerializer(document).data, status=status.HTTP_201_CREATED)


class EmployeeDocumentDownloadView(APIView):
    permission_classes = [IsAuthenticated, TenantOrganizationPermission]

    def get(self, request, employee_pk, document_pk):
        employee = get_object_or_404(EmployeeViewSet().get_queryset_for_request(request), pk=employee_pk)
        document = get_object_or_404(employee.documents, pk=document_pk)
        if request.membership.role not in ADMIN_ROLES:
            if request.membership.role != Membership.Role.EMPLOYEE or document.visibility != EmployeeDocument.Visibility.EMPLOYEE:
                raise PermissionDenied("You cannot access this employee document.")
        try:
            file_obj = default_storage.open(document.storage_key, "rb")
        except FileNotFoundError:
            return Response({"detail": "The stored document is unavailable."}, status=status.HTTP_404_NOT_FOUND)
        return FileResponse(file_obj, as_attachment=True, filename=document.display_name)


