from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import ExitCaseViewSet, ClearanceTaskViewSet, FinalSettlementViewSet
router = DefaultRouter()
router.register("cases", ExitCaseViewSet, basename="exit-case")
router.register("clearance", ClearanceTaskViewSet, basename="exit-clearance")
router.register("settlements", FinalSettlementViewSet, basename="exit-settlement")
urlpatterns = [path("", include(router.urls))]
