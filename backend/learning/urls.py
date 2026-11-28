from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import CourseViewSet, LearningAssignmentViewSet

router = DefaultRouter()
router.register("courses", CourseViewSet, basename="learning-course")
router.register("assignments", LearningAssignmentViewSet, basename="learning-assignment")

urlpatterns = [path("", include(router.urls))]
