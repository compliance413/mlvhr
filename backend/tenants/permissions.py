from rest_framework.permissions import BasePermission
from .models import Membership


class IsTenantMember(BasePermission):
    message = "You do not have access to this company."

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        tenant_id = request.headers.get("X-MLVHR-Tenant")
        if not tenant_id:
            return view.action in {"list", "create"}
        membership = Membership.objects.filter(tenant_id=tenant_id, user=request.user, status=Membership.Status.ACTIVE).first()
        if membership is None:
            return False
        request.tenant = membership.tenant
        request.membership = membership
        return True


class IsTenantAdmin(IsTenantMember):
    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        if view.action in {"list", "create", "retrieve"} and not getattr(request, "tenant", None):
            return True
        return bool(getattr(request, "membership", None) and request.membership.role == Membership.Role.HR_ADMIN)
