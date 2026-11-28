from django.contrib import admin

from .models import FeedbackRequest, Goal, PeerFeedback, PerformanceCycle, PerformanceReview


@admin.register(PerformanceCycle)
class PerformanceCycleAdmin(admin.ModelAdmin):
    list_display = ("name", "tenant", "start_date", "end_date", "status")
    list_filter = ("tenant", "status")


@admin.register(Goal)
class GoalAdmin(admin.ModelAdmin):
    list_display = ("title", "employee", "cycle", "progress", "status")
    list_filter = ("tenant", "status")


admin.site.register(PerformanceReview)
admin.site.register(FeedbackRequest)
admin.site.register(PeerFeedback)
