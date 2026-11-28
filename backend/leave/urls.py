from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    EmployeeLeaveAssignmentViewSet, LeaveAccrualView, LeaveBalanceTransactionViewSet,
    LeaveBalanceView, LeavePolicyEntitlementViewSet, LeavePolicyViewSet,
    LeaveRequestViewSet, LeaveTypeViewSet,
)

router = DefaultRouter()
router.register("types", LeaveTypeViewSet, basename="leave-type")
router.register("policies", LeavePolicyViewSet, basename="leave-policy")
router.register("entitlements", LeavePolicyEntitlementViewSet, basename="leave-entitlement")
router.register("assignments", EmployeeLeaveAssignmentViewSet, basename="leave-assignment")
router.register("requests", LeaveRequestViewSet, basename="leave-request")
router.register("transactions", LeaveBalanceTransactionViewSet, basename="leave-transaction")

urlpatterns = [
    path("balances/", LeaveBalanceView.as_view(), name="leave-balances"),
    path("accrue/", LeaveAccrualView.as_view(), name="leave-accrue"),
    path("", include(router.urls)),
]
