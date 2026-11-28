from datetime import date
from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from organization.models import Employee
from tenants.models import Membership
from .models import EmployeeLeaveAssignment, LeaveBalanceTransaction, LeavePolicy, LeavePolicyEntitlement, LeaveRequest, LeaveType
from .permissions import ADMIN_ROLES, TenantLeaveAdminWritePermission, TenantLeavePermission
from .serializers import (
    EmployeeLeaveAssignmentSerializer, LeaveBalanceTransactionSerializer, LeavePolicyEntitlementSerializer,
    LeavePolicySerializer, LeaveRequestSerializer, LeaveTypeSerializer,
)
from .services import accrue_leave, available_entitlement, balance_for, leave_days, post_leave_debit


def visible_employee_ids(request):
    if request.membership.role in ADMIN_ROLES:
        return None
    employee_id = request.employee_profile_id
    if not employee_id:
        return []
    if request.membership.role == Membership.Role.EMPLOYEE:
        return [employee_id]
    if request.membership.role == Membership.Role.MANAGER:
        direct_reports = Employee.objects.filter(tenant=request.tenant, manager_id=employee_id).values_list("id", flat=True)
        return list(direct_reports) + [employee_id]
    return []


class TenantLeaveViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, TenantLeaveAdminWritePermission]
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant)


class LeaveTypeViewSet(TenantLeaveViewSet):
    serializer_class = LeaveTypeSerializer

    def get_queryset(self):
        return LeaveType.objects.filter(tenant=self.request.tenant)


class LeavePolicyViewSet(TenantLeaveViewSet):
    serializer_class = LeavePolicySerializer

    def get_queryset(self):
        return LeavePolicy.objects.filter(tenant=self.request.tenant)


class LeavePolicyEntitlementViewSet(TenantLeaveViewSet):
    serializer_class = LeavePolicyEntitlementSerializer

    def get_queryset(self):
        return LeavePolicyEntitlement.objects.filter(tenant=self.request.tenant).select_related("policy", "leave_type")


class EmployeeLeaveAssignmentViewSet(TenantLeaveViewSet):
    serializer_class = EmployeeLeaveAssignmentSerializer

    def get_queryset(self):
        qs = EmployeeLeaveAssignment.objects.filter(tenant=self.request.tenant).select_related("employee", "policy")
        employee_ids = visible_employee_ids(self.request)
        return qs if employee_ids is None else qs.filter(employee_id__in=employee_ids)


class LeaveRequestViewSet(viewsets.ModelViewSet):
    serializer_class = LeaveRequestSerializer
    permission_classes = [IsAuthenticated, TenantLeavePermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = LeaveRequest.objects.filter(tenant=self.request.tenant).select_related("employee", "leave_type", "decided_by", "supporting_document")
        employee_ids = visible_employee_ids(self.request)
        return qs if employee_ids is None else qs.filter(employee_id__in=employee_ids)

    @transaction.atomic
    def perform_create(self, serializer):
        if not self.request.employee_profile_id:
            raise ValidationError({"detail": "Your MLVHR login is not linked to an employee profile."})
        serializer.save(
            tenant=self.request.tenant,
            employee_id=self.request.employee_profile_id,
            requested_days=serializer.computed_days,
        )

    @action(detail=True, methods=["post"], url_path="decide")
    @transaction.atomic
    def decide(self, request, pk=None):
        leave_request = self.get_object()
        if leave_request.employee_id == request.employee_profile_id:
            raise PermissionDenied("You cannot decide your own leave request.")
        if request.membership.role not in ADMIN_ROLES and leave_request.employee.manager_id != request.employee_profile_id:
            raise PermissionDenied("Only the employee's manager or a company administrator can decide this request.")
        if leave_request.status != LeaveRequest.Status.PENDING:
            raise ValidationError({"detail": "This leave request has already been decided."})
        decision = request.data.get("decision")
        if decision not in {"approve", "reject"}:
            raise ValidationError({"decision": "Choose approve or reject."})
        if decision == "approve":
            Employee.objects.select_for_update().get(pk=leave_request.employee_id)
            _, entitlement = available_entitlement(
                leave_request.employee, leave_request.leave_type, leave_request.start_date, leave_request.end_date,
            )
            current = balance_for(leave_request.employee, leave_request.leave_type)
            if not entitlement:
                raise ValidationError({"detail": "The employee no longer has an active entitlement for these dates."})
            if current < leave_request.requested_days and not entitlement.negative_allowed:
                raise ValidationError({"detail": f"Insufficient leave balance: {current} day(s) remain."})
        leave_request.status = LeaveRequest.Status.APPROVED if decision == "approve" else LeaveRequest.Status.REJECTED
        leave_request.decided_by = request.user
        leave_request.decided_at = timezone.now()
        leave_request.decision_note = str(request.data.get("note", ""))[:500]
        leave_request.save(update_fields=["status", "decided_by", "decided_at", "decision_note", "updated_at"])
        if decision == "approve":
            post_leave_debit(leave_request, request.user)
        return Response(self.get_serializer(leave_request).data)

    @action(detail=True, methods=["post"], url_path="cancel")
    @transaction.atomic
    def cancel(self, request, pk=None):
        leave_request = self.get_object()
        if leave_request.employee_id != request.employee_profile_id and request.membership.role not in ADMIN_ROLES:
            raise PermissionDenied("You can only cancel your own request.")
        if leave_request.status != LeaveRequest.Status.PENDING:
            raise ValidationError({"detail": "Only pending requests can be cancelled."})
        leave_request.status = LeaveRequest.Status.CANCELLED
        leave_request.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(leave_request).data)


class LeaveBalanceView(APIView):
    permission_classes = [IsAuthenticated, TenantLeavePermission]

    def get(self, request):
        employee_ids = visible_employee_ids(request)
        employees = Employee.objects.filter(tenant=request.tenant, status=Employee.Status.ACTIVE).select_related("department")
        if employee_ids is not None:
            employees = employees.filter(id__in=employee_ids)
        as_of = timezone.localdate()
        output = []
        for employee in employees:
            assignment = EmployeeLeaveAssignment.objects.filter(
                tenant=request.tenant, employee=employee, effective_from__lte=as_of,
            ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=as_of)).select_related("policy").first()
            if not assignment:
                continue
            if not assignment.policy.active or assignment.policy.effective_from > as_of or (assignment.policy.effective_to and assignment.policy.effective_to < as_of):
                continue
            for entitlement in assignment.policy.entitlements.filter(tenant=request.tenant).select_related("leave_type"):
                output.append({
                    "employee": str(employee.id),
                    "employee_name": employee.legal_name,
                    "employee_number": employee.employee_number,
                    "leave_type": str(entitlement.leave_type_id),
                    "leave_type_name": entitlement.leave_type.name,
                    "policy_name": assignment.policy.name,
                    "annual_entitlement": entitlement.annual_entitlement,
                    "balance": balance_for(employee, entitlement.leave_type),
                    "carry_forward_limit": entitlement.carry_forward_limit,
                    "paid": entitlement.leave_type.paid,
                })
        return Response(output)


class LeaveBalanceTransactionViewSet(viewsets.ModelViewSet):
    serializer_class = LeaveBalanceTransactionSerializer
    permission_classes = [IsAuthenticated, TenantLeaveAdminWritePermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = LeaveBalanceTransaction.objects.filter(tenant=self.request.tenant).select_related("employee", "leave_type")
        employee_ids = visible_employee_ids(self.request)
        return qs if employee_ids is None else qs.filter(employee_id__in=employee_ids)

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant, created_by=self.request.user)


class LeaveAccrualView(APIView):
    permission_classes = [IsAuthenticated, TenantLeaveAdminWritePermission]

    def post(self, request):
        raw_date = request.data.get("as_of")
        if raw_date:
            try:
                as_of = date.fromisoformat(raw_date)
            except (TypeError, ValueError):
                raise ValidationError({"as_of": "Use the YYYY-MM-DD date format."})
        else:
            as_of = timezone.localdate()
        created_count = accrue_leave(as_of=as_of, tenant=request.tenant)
        return Response({"as_of": as_of, "transactions_created": created_count}, status=status.HTTP_200_OK)
