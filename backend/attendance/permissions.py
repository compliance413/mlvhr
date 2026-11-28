from rest_framework.permissions import BasePermission
from tenants.models import Membership
from organization.models import Employee


ALLOWED_ROLES = {
    Membership.Role.HR_ADMIN,
    Membership.Role.PAYROLL_ADMIN,
    Membership.Role.MANAGER,
    Membership.Role.EMPLOYEE,
}
ADMIN_ROLES = {Membership.Role.HR_ADMIN, Membership.Role.PAYROLL_ADMIN}


class TenantAttendancePermission(BasePermission):
    message = "You do not have attendance access for this company."

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        tenant_id = request.headers.get("X-MLVHR-Tenant")
        if not tenant_id:
            return False
        membership = Membership.objects.select_related("tenant").filter(
            tenant_id=tenant_id,
            user=request.user,
            status=Membership.Status.ACTIVE,
            tenant__status="active",
        ).first()
        if not membership or membership.role not in ALLOWED_ROLES:
            return False
        request.tenant = membership.tenant
        request.membership = membership
        request.employee_profile_id = Employee.objects.filter(
            tenant=membership.tenant, user=request.user
        ).values_list("id", flat=True).first()
        return True

    def has_object_permission(self, request, view, obj):
        return obj.tenant_id == request.tenant.id


class TenantAttendanceAdminPermission(TenantAttendancePermission):
    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.method in {"GET", "HEAD", "OPTIONS"} or request.membership.role in ADMIN_ROLES
