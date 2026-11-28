from django.contrib import admin

from .models import Application, Candidate, Interview, InterviewFeedback, JobRequisition, Offer


@admin.register(JobRequisition)
class JobRequisitionAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "tenant", "status", "openings", "created_at")
    list_filter = ("tenant", "status", "employment_type")
    search_fields = ("code", "title")


@admin.register(Candidate)
class CandidateAdmin(admin.ModelAdmin):
    list_display = ("first_name", "last_name", "email", "tenant", "created_at")
    list_filter = ("tenant", "source")
    search_fields = ("first_name", "last_name", "email")


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("candidate", "requisition", "stage", "tenant", "applied_at")
    list_filter = ("tenant", "stage")


admin.site.register(Interview)
admin.site.register(InterviewFeedback)
admin.site.register(Offer)
