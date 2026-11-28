from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import ApplicationViewSet, CandidateViewSet, InterviewViewSet, JobRequisitionViewSet, OfferViewSet, RecruitmentInterviewersView

router = DefaultRouter()
router.register("requisitions", JobRequisitionViewSet, basename="recruitment-requisition")
router.register("candidates", CandidateViewSet, basename="recruitment-candidate")
router.register("applications", ApplicationViewSet, basename="recruitment-application")
router.register("interviews", InterviewViewSet, basename="recruitment-interview")
router.register("offers", OfferViewSet, basename="recruitment-offer")

urlpatterns = [path("interviewers/", RecruitmentInterviewersView.as_view(), name="recruitment-interviewers"), path("", include(router.urls))]
