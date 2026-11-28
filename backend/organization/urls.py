from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import (
    DepartmentViewSet, DesignationViewSet, EmployeeDocumentDownloadView,
    EmployeeDocumentListCreateView, EmployeeViewSet, LocationViewSet,
    EmployeeProfileChangeRequestViewSet,
)

router = DefaultRouter()
router.register("departments", DepartmentViewSet, basename="department")
router.register("locations", LocationViewSet, basename="location")
router.register("designations", DesignationViewSet, basename="designation")
router.register("employees", EmployeeViewSet, basename="employee")
router.register("profile-change-requests", EmployeeProfileChangeRequestViewSet, basename="profile-change-request")

urlpatterns = [
    path("", include(router.urls)),
    path("employees/<uuid:employee_pk>/documents/", EmployeeDocumentListCreateView.as_view(), name="employee-documents"),
    path("employees/<uuid:employee_pk>/documents/<uuid:document_pk>/download/", EmployeeDocumentDownloadView.as_view(), name="employee-document-download"),
]
