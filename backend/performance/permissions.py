from rest_framework.permissions import BasePermission

from organization.models import Employee
from tenants.models import Membership, Tenant

PERFORMANCE_ADMINS = {Membership.Role.HR_ADMIN, Membership.Role.PAYROLL_ADMIN}
PERFORMANCE_ROLES = PERFORMANCE_ADMINS | {Membership.Role.MANAGER, Membership.Role.EMPLOYEE}


class PerformancePermission(BasePermission):
    message = "You do not have performance management access for this company."

    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        tenant_id = request.headers.get("X-MLVHR-Tenant")
        if not tenant_id:
            return False
        membership = Membership.objects.select_related("tenant").filter(
            tenant_id=tenant_id, user=request.user, status=Membership.Status.ACTIVE,
            tenant__status=Tenant.Status.ACTIVE,
        ).first()
        if not membership or membership.role not in PERFORMANCE_ROLES:
            return False
        request.tenant = membership.tenant
        request.membership = membership
        request.employee_profile_id = Employee.objects.filter(tenant=membership.tenant, user=request.user).values_list("id", flat=True).first()
        return True


class PerformanceAdminPermission(PerformancePermission):
    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.membership.role in PERFORMANCE_ADMINS
