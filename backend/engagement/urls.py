from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import AnnouncementViewSet, CelebrationView, ColleagueView, RecognitionViewSet, SurveyQuestionViewSet, SurveyResponseViewSet, SurveyViewSet

router = DefaultRouter()
router.register("announcements", AnnouncementViewSet, basename="engagement-announcement")
router.register("surveys", SurveyViewSet, basename="engagement-survey")
router.register("survey-questions", SurveyQuestionViewSet, basename="engagement-survey-question")
router.register("survey-responses", SurveyResponseViewSet, basename="engagement-survey-response")
router.register("recognitions", RecognitionViewSet, basename="engagement-recognition")

urlpatterns = [path("celebrations/", CelebrationView.as_view(), name="engagement-celebrations"), path("colleagues/", ColleagueView.as_view(), name="engagement-colleagues"), path("", include(router.urls))]
