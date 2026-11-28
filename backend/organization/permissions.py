from rest_framework.permissions import BasePermission
from tenants.models import Membership
from .models import Employee


ADMIN_ROLES = {Membership.Role.HR_ADMIN, Membership.Role.PAYROLL_ADMIN}


class TenantOrganizationPermission(BasePermission):
    """Require a valid X-MLVHR-Tenant membership for organization endpoints."""
    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        tenant_id = request.headers.get("X-MLVHR-Tenant")
        if not tenant_id:
            return False
        membership = Membership.objects.select_related("tenant").filter(
            tenant_id=tenant_id, user=request.user, status=Membership.Status.ACTIVE,
            tenant__status="active",
        ).first()
        if not membership:
            return False
        request.tenant = membership.tenant
        request.membership = membership
        request.employee_profile_id = Employee.objects.filter(tenant=membership.tenant, user=request.user).values_list("id", flat=True).first()
        return True

    def has_object_permission(self, request, view, obj):
        return obj.tenant_id == request.tenant.id


class TenantAdminWritePermission(TenantOrganizationPermission):
    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.method in {"GET", "HEAD", "OPTIONS"} or request.membership.role in ADMIN_ROLES


class EmployeeRecordPermission(TenantOrganizationPermission):
    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        role = request.membership.role
        if request.method in {"GET", "HEAD", "OPTIONS"}:
            return role in ADMIN_ROLES | {Membership.Role.MANAGER, Membership.Role.EMPLOYEE}
        return role in ADMIN_ROLES

    def has_object_permission(self, request, view, obj):
        if obj.tenant_id != request.tenant.id:
            return False
        if request.membership.role in ADMIN_ROLES:
            return True
        if request.membership.role == Membership.Role.EMPLOYEE:
            return obj.user_id == request.user.id
        if request.membership.role == Membership.Role.MANAGER:
            return obj.manager_id == request.employee_profile_id
        return False
