from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import ClearanceTask, ExitCase, FinalSettlement
from .permissions import ADMINS, ExitPermission, PAYROLL
from .serializers import ClearanceTaskSerializer, ExitCaseSerializer, FinalSettlementSerializer

class ExitCaseViewSet(viewsets.ModelViewSet):
    serializer_class = ExitCaseSerializer
    permission_classes = [IsAuthenticated, ExitPermission]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = ExitCase.objects.filter(tenant=self.request.tenant).select_related("employee", "reviewed_by")
        if self.request.membership.role in ADMINS:
            return qs
        if self.request.membership.role == "manager":
            return qs.filter(employee__manager_id=self.request.employee_profile_id)
        return qs.filter(employee__user=self.request.user)

    def create(self, request, *args, **kwargs):
        if not request.employee_profile_id and request.membership.role not in ADMINS:
            raise PermissionDenied("A linked employee profile is required to submit a resignation.")
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        role = self.request.membership.role
        employee = serializer.validated_data.get("employee")
        if role not in ADMINS:
            if employee and employee.id != self.request.employee_profile_id:
                raise PermissionDenied("You may submit a resignation only for yourself.")
            serializer.save(tenant=self.request.tenant, employee_id=self.request.employee_profile_id)
        else:
            serializer.save(tenant=self.request.tenant)

    def update(self, request, *args, **kwargs):
        case = self.get_object()
        if request.membership.role not in ADMINS or case.status != ExitCase.Status.SUBMITTED:
            raise PermissionDenied("Only HR can edit submitted exit details.")
        return super().update(request, *args, **kwargs)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        if request.membership.role not in ADMINS:
            raise PermissionDenied("Only HR can approve resignations.")
        case = self.get_object()
        if case.status != ExitCase.Status.SUBMITTED:
            raise ValidationError({"detail": "Only submitted resignations can be approved."})
        last_day = parse_date(str(request.data.get("approved_last_day", case.requested_last_day)))
        if not last_day or last_day < case.employee.hire_date:
            raise ValidationError({"approved_last_day": "Enter a valid last working day on or after the employee's hire date."})
        case.approved_last_day = last_day
        case.status = ExitCase.Status.APPROVED
        case.review_note = request.data.get("review_note", "")
        case.reviewed_by = request.user
        case.reviewed_at = timezone.now()
        case.save()
        defaults = [("Return company assets", "IT"), ("Knowledge transfer", "Manager"), ("Revoke system access", "IT"), ("Complete HR exit documents", "HR")]
        for title, department in defaults:
            ClearanceTask.objects.get_or_create(tenant=request.tenant, exit_case=case, title=title, defaults={"department": department})
        return Response(self.get_serializer(case).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        if request.membership.role not in ADMINS:
            raise PermissionDenied("Only HR can reject resignations.")
        case = self.get_object()
        if case.status != ExitCase.Status.SUBMITTED:
            raise ValidationError({"detail": "Only submitted resignations can be rejected."})
        case.status = ExitCase.Status.REJECTED
        case.review_note = request.data.get("review_note", "")
        case.reviewed_by = request.user
        case.reviewed_at = timezone.now()
        case.save()
        return Response(self.get_serializer(case).data)

    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        case = self.get_object()
        if case.employee.user_id != request.user.id or case.status != ExitCase.Status.SUBMITTED:
            raise PermissionDenied("Only your submitted resignation can be withdrawn.")
        case.status = ExitCase.Status.WITHDRAWN
        case.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(case).data)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        if request.membership.role not in ADMINS:
            raise PermissionDenied("Only HR can complete an exit.")
        case = self.get_object()
        if case.status != ExitCase.Status.APPROVED:
            raise ValidationError({"detail": "Only approved exits can be completed."})
        if case.clearance_tasks.filter(status=ClearanceTask.Status.PENDING).exists():
            raise ValidationError({"detail": "Complete or waive all clearance tasks first."})
        if not hasattr(case, "settlement") or case.settlement.status != FinalSettlement.Status.PAID:
            raise ValidationError({"detail": "Record the final settlement as paid first."})
        case.status = ExitCase.Status.COMPLETED
        case.employee.status = "exited"
        case.employee.exit_date = case.approved_last_day
        case.employee.save(update_fields=["status", "exit_date", "updated_at"])
        case.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(case).data)

class ClearanceTaskViewSet(viewsets.ModelViewSet):
    serializer_class = ClearanceTaskSerializer
    permission_classes = [IsAuthenticated, ExitPermission]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = ClearanceTask.objects.filter(tenant=self.request.tenant).select_related("exit_case__employee", "assigned_to")
        if self.request.membership.role in ADMINS:
            return qs
        if self.request.membership.role == "manager":
            return qs.filter(exit_case__employee__manager_id=self.request.employee_profile_id)
        return qs.filter(exit_case__employee__user=self.request.user)

    def create(self, request, *args, **kwargs):
        if request.membership.role not in ADMINS:
            raise PermissionDenied("Only HR can add clearance tasks.")
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant)

    def update(self, request, *args, **kwargs):
        task = self.get_object()
        if request.membership.role not in ADMINS and task.assigned_to_id != request.user.id:
            raise PermissionDenied("Only HR or the assigned person can update this task.")
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        status_value = serializer.validated_data.get("status")
        serializer.save(completed_at=timezone.now() if status_value in ("completed", "waived") else None)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        task = self.get_object()
        if request.membership.role not in ADMINS and task.assigned_to_id != request.user.id:
            raise PermissionDenied("Only HR or the assigned person can complete this task.")
        task.status = ClearanceTask.Status.COMPLETED
        task.note = request.data.get("note", task.note)
        task.completed_at = timezone.now()
        task.save(update_fields=["status", "note", "completed_at", "updated_at"])
        return Response(self.get_serializer(task).data)

    @action(detail=True, methods=["post"])
    def waive(self, request, pk=None):
        if request.membership.role not in ADMINS:
            raise PermissionDenied("Only HR can waive a clearance task.")
        task = self.get_object()
        task.status = ClearanceTask.Status.WAIVED
        task.note = request.data.get("note", task.note)
        task.completed_at = timezone.now()
        task.save(update_fields=["status", "note", "completed_at", "updated_at"])
        return Response(self.get_serializer(task).data)

class FinalSettlementViewSet(viewsets.ModelViewSet):
    serializer_class = FinalSettlementSerializer
    permission_classes = [IsAuthenticated, ExitPermission]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = FinalSettlement.objects.filter(tenant=self.request.tenant).select_related("exit_case__employee", "prepared_by")
        if self.request.membership.role in ADMINS:
            return qs
        if self.request.membership.role == "manager":
            return qs.filter(exit_case__employee__manager_id=self.request.employee_profile_id)
        return qs.filter(exit_case__employee__user=self.request.user)

    def create(self, request, *args, **kwargs):
        if request.membership.role not in PAYROLL:
            raise PermissionDenied("Only Payroll Admin can prepare final settlements.")
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant, prepared_by=self.request.user)

    def update(self, request, *args, **kwargs):
        if request.membership.role not in PAYROLL:
            raise PermissionDenied("Only Payroll Admin can update final settlements.")
        settlement = self.get_object()
        if settlement.status == FinalSettlement.Status.PAID:
            raise ValidationError({"detail": "Paid settlements cannot be changed."})
        return super().update(request, *args, **kwargs)
