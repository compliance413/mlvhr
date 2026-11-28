from django.contrib import admin

from .models import Announcement, Recognition, Survey, SurveyAnswer, SurveyQuestion, SurveyResponse


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ("title", "tenant", "status", "pinned", "starts_at", "ends_at")
    list_filter = ("tenant", "status", "pinned")


@admin.register(Survey)
class SurveyAdmin(admin.ModelAdmin):
    list_display = ("title", "tenant", "status", "anonymous", "starts_at", "ends_at")
    list_filter = ("tenant", "status", "anonymous")


admin.site.register(SurveyQuestion)
admin.site.register(SurveyResponse)
admin.site.register(SurveyAnswer)
admin.site.register(Recognition)
