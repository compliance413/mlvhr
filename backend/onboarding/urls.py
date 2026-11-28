from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import OnboardingCaseViewSet, OnboardingDocumentViewSet, OnboardingTaskViewSet, OnboardingTemplateTaskViewSet, OnboardingTemplateViewSet

router = DefaultRouter()
router.register("templates", OnboardingTemplateViewSet, basename="onboarding-template")
router.register("template-tasks", OnboardingTemplateTaskViewSet, basename="onboarding-template-task")
router.register("cases", OnboardingCaseViewSet, basename="onboarding-case")
router.register("tasks", OnboardingTaskViewSet, basename="onboarding-task")
router.register("documents", OnboardingDocumentViewSet, basename="onboarding-document")

urlpatterns = [path("", include(router.urls))]
