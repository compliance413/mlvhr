from django.urls import path
from .views import AnalyticsDashboardView, AnalyticsExportView
urlpatterns=[path("dashboard/",AnalyticsDashboardView.as_view(),name="analytics-dashboard"),path("export/",AnalyticsExportView.as_view(),name="analytics-export")]
