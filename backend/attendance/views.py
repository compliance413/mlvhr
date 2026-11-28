from datetime import date, datetime, timedelta

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from organization.models import Employee
from tenants.models import Membership
from .models import AttendanceRecord, EmployeeShiftAssignment, Holiday, HolidayCalendar, RegularizationRequest, Shift
from .permissions import ADMIN_ROLES, TenantAttendanceAdminPermission, TenantAttendancePermission
from .serializers import (
    AttendanceRecordSerializer, EmployeeShiftAssignmentSerializer, HolidayCalendarSerializer,
    HolidaySerializer, RegularizationRequestSerializer, ShiftSerializer,
)


def visible_employee_ids(request):
    role = request.membership.role
    if role in ADMIN_ROLES:
        return None
    employee_id = request.employee_profile_id
    if not employee_id:
        return []
    if role == Membership.Role.EMPLOYEE:
        return [employee_id]
    if role == Membership.Role.MANAGER:
        return list(Employee.objects.filter(tenant=request.tenant, manager_id=employee_id).values_list("id", flat=True)) + [employee_id]
    return []


def scheduled_shift(employee, work_date):
    assignment = EmployeeShiftAssignment.objects.filter(
        tenant=employee.tenant,
        employee=employee,
        effective_from__lte=work_date,
    ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=work_date)).select_related("shift").first()
    return assignment.shift if assignment else None


def calculate_worked_and_overtime(employee, work_date, check_in_at, check_out_at):
    worked = max(0, int((check_out_at - check_in_at).total_seconds() // 60))
    shift = scheduled_shift(employee, work_date)
    if not shift:
        return worked, 0
    scheduled_minutes = int((datetime.combine(date.min, shift.end_time) - datetime.combine(date.min, shift.start_time)).total_seconds() // 60)
    if scheduled_minutes <= 0:
        scheduled_minutes += 24 * 60
    worked = max(0, worked - shift.break_minutes)
    required = max(0, scheduled_minutes - shift.break_minutes)
    return worked, max(0, worked - required)


class TenantAttendanceViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, TenantAttendanceAdminPermission]
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant)


class ShiftViewSet(TenantAttendanceViewSet):
    serializer_class = ShiftSerializer

    def get_queryset(self):
        return Shift.objects.filter(tenant=self.request.tenant)


class EmployeeShiftAssignmentViewSet(TenantAttendanceViewSet):
    serializer_class = EmployeeShiftAssignmentSerializer

    def get_queryset(self):
        return EmployeeShiftAssignment.objects.filter(tenant=self.request.tenant).select_related("employee", "shift")

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant, assigned_by=self.request.user)


class HolidayCalendarViewSet(TenantAttendanceViewSet):
    serializer_class = HolidayCalendarSerializer

    def get_queryset(self):
        return HolidayCalendar.objects.filter(tenant=self.request.tenant).select_related("location")


class HolidayViewSet(TenantAttendanceViewSet):
    serializer_class = HolidaySerializer

    def get_queryset(self):
        return Holiday.objects.filter(tenant=self.request.tenant).select_related("calendar")


class AttendanceRecordViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AttendanceRecordSerializer
    permission_classes = [IsAuthenticated, TenantAttendancePermission]

    def get_queryset(self):
        qs = AttendanceRecord.objects.filter(tenant=self.request.tenant).select_related("employee", "employee__department")
        employee_ids = visible_employee_ids(self.request)
        return qs if employee_ids is None else qs.filter(employee_id__in=employee_ids)

    @action(detail=False, methods=["post"], url_path="check-in")
    def check_in(self, request):
        employee = self._current_employee(request)
        today = timezone.localdate()
        record, created = AttendanceRecord.objects.get_or_create(
            tenant=request.tenant,
            employee=employee,
            work_date=today,
            defaults={"check_in_at": timezone.now(), "source": AttendanceRecord.Source.SELF_SERVICE, "status": AttendanceRecord.Status.IN_PROGRESS},
        )
        if not created:
            raise ValidationError({"detail": "A check-in record already exists for today."})
        return Response(self.get_serializer(record).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path="check-out")
    def check_out(self, request):
        employee = self._current_employee(request)
        today = timezone.localdate()
        cutoff = timezone.now() - timedelta(hours=24)
        record = AttendanceRecord.objects.filter(
            tenant=request.tenant,
            employee=employee,
            work_date__lte=today,
            check_in_at__gte=cutoff,
            check_out_at__isnull=True,
        ).order_by("-work_date").first()
        if not record or not record.check_in_at:
            raise ValidationError({"detail": "Check in before checking out."})
        if record.check_out_at:
            raise ValidationError({"detail": "A check-out record already exists for today."})
        record.check_out_at = timezone.now()
        record.worked_minutes, record.overtime_minutes = calculate_worked_and_overtime(
            employee, record.work_date, record.check_in_at, record.check_out_at,
        )
        record.status = AttendanceRecord.Status.COMPLETE
        record.save(update_fields=["check_out_at", "worked_minutes", "overtime_minutes", "status", "updated_at"])
        return Response(self.get_serializer(record).data)

    @staticmethod
    def _current_employee(request):
        if not request.employee_profile_id:
            raise ValidationError({"detail": "Your MLVHR user account is not linked to an employee profile."})
        return get_object_or_404(Employee, pk=request.employee_profile_id, tenant=request.tenant)


class RegularizationRequestViewSet(viewsets.ModelViewSet):
    serializer_class = RegularizationRequestSerializer
    permission_classes = [IsAuthenticated, TenantAttendancePermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = RegularizationRequest.objects.filter(tenant=self.request.tenant).select_related("employee", "decided_by")
        employee_ids = visible_employee_ids(self.request)
        return qs if employee_ids is None else qs.filter(employee_id__in=employee_ids)

    def perform_create(self, serializer):
        if not self.request.employee_profile_id:
            raise ValidationError({"detail": "Your MLVHR user account is not linked to an employee profile."})
        serializer.save(tenant=self.request.tenant, employee_id=self.request.employee_profile_id)

    @action(detail=True, methods=["post"], url_path="decide")
    @transaction.atomic
    def decide(self, request, pk=None):
        regularization = self.get_object()
        if regularization.employee_id == request.employee_profile_id:
            raise PermissionDenied("You cannot decide your own regularization request.")
        if request.membership.role not in ADMIN_ROLES and regularization.employee.manager_id != request.employee_profile_id:
            raise PermissionDenied("Only the employee's manager or a company administrator can decide this request.")
        if regularization.status != RegularizationRequest.Status.PENDING:
            raise ValidationError({"detail": "This regularization request has already been decided."})
        decision = request.data.get("decision")
        if decision not in {"approve", "reject"}:
            raise ValidationError({"decision": "Choose approve or reject."})
        regularization.status = RegularizationRequest.Status.APPROVED if decision == "approve" else RegularizationRequest.Status.REJECTED
        regularization.decided_by = request.user
        regularization.decided_at = timezone.now()
        regularization.decision_note = str(request.data.get("note", ""))[:500]
        regularization.save(update_fields=["status", "decided_by", "decided_at", "decision_note", "updated_at"])

        if decision == "approve":
            record, _ = AttendanceRecord.objects.get_or_create(
                tenant=request.tenant,
                employee=regularization.employee,
                work_date=regularization.work_date,
            )
            record.check_in_at = regularization.requested_check_in
            record.check_out_at = regularization.requested_check_out
            record.source = AttendanceRecord.Source.REGULARIZATION
            record.status = AttendanceRecord.Status.REGULARIZED
            record.worked_minutes, record.overtime_minutes = calculate_worked_and_overtime(
                regularization.employee,
                regularization.work_date,
                record.check_in_at,
                record.check_out_at,
            )
            record.save()
        return Response(self.get_serializer(regularization).data)
