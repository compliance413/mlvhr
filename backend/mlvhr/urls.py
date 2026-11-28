from django.contrib import admin
from django.conf import settings
from django.http import JsonResponse
from django.urls import include, path
from django.views.generic import TemplateView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

urlpatterns = [
    path("api/health/", lambda request: JsonResponse({"status": "ok"}), name="health"),
    path("admin/", admin.site.urls),
    path("api/auth/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/auth/", include("accounts.urls")),
    path("api/tenants/", include("tenants.urls")),
    path("api/organization/", include("organization.urls")),
    path("api/attendance/", include("attendance.urls")),
    path("api/leave/", include("leave.urls")),
    path("api/payroll/", include("payroll.urls")),
    path("api/recruitment/", include("recruitment.urls")),
    path("api/onboarding/", include("onboarding.urls")),
    path("api/performance/", include("performance.urls")),
    path("api/learning/", include("learning.urls")),
    path("api/engagement/", include("engagement.urls")),
    path("api/exits/", include("exit_management.urls")),
    path("api/analytics/", include("analytics.urls")),
]

if settings.FRONTEND_DIST.joinpath("index.html").exists():
    urlpatterns.insert(0, path("", TemplateView.as_view(template_name="index.html"), name="mlvhr-frontend"))
