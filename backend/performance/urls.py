from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import FeedbackRequestViewSet, GoalViewSet, PerformanceCycleViewSet, PerformanceMembersView, PerformanceReviewViewSet

router = DefaultRouter()
router.register("cycles", PerformanceCycleViewSet, basename="performance-cycle")
router.register("goals", GoalViewSet, basename="performance-goal")
router.register("reviews", PerformanceReviewViewSet, basename="performance-review")
router.register("feedback-requests", FeedbackRequestViewSet, basename="performance-feedback-request")

urlpatterns = [path("members/", PerformanceMembersView.as_view(), name="performance-members"), path("", include(router.urls))]
