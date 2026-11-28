from rest_framework.permissions import BasePermission
from tenants.models import Membership, Tenant
from organization.models import Employee

ADMINS = {Membership.Role.HR_ADMIN, Membership.Role.PAYROLL_ADMIN}
PAYROLL = {Membership.Role.PAYROLL_ADMIN}
ROLES = ADMINS | {Membership.Role.MANAGER, Membership.Role.EMPLOYEE}

class ExitPermission(BasePermission):
    def has_permission(self, request, view):
        if not request.user.is_authenticated:
            return False
        membership = Membership.objects.select_related("tenant").filter(tenant_id=request.headers.get("X-MLVHR-Tenant"), user=request.user, status=Membership.Status.ACTIVE, tenant__status=Tenant.Status.ACTIVE).first()
        if not membership or membership.role not in ROLES:
            return False
        request.tenant, request.membership = membership.tenant, membership
        request.employee_profile_id = Employee.objects.filter(tenant=membership.tenant, user=request.user).values_list("id", flat=True).first()
        return True
