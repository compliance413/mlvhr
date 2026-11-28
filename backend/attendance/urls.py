from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AttendanceRecordViewSet, EmployeeShiftAssignmentViewSet, HolidayCalendarViewSet,
    HolidayViewSet, RegularizationRequestViewSet, ShiftViewSet,
)

router = DefaultRouter()
router.register("shifts", ShiftViewSet, basename="attendance-shift")
router.register("shift-assignments", EmployeeShiftAssignmentViewSet, basename="attendance-shift-assignment")
router.register("holiday-calendars", HolidayCalendarViewSet, basename="attendance-holiday-calendar")
router.register("holidays", HolidayViewSet, basename="attendance-holiday")
router.register("records", AttendanceRecordViewSet, basename="attendance-record")
router.register("regularizations", RegularizationRequestViewSet, basename="attendance-regularization")

urlpatterns = [path("", include(router.urls))]
