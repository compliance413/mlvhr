from django.contrib import admin

from .models import OnboardingCase, OnboardingDocument, OnboardingTask, OnboardingTemplate, OnboardingTemplateTask


@admin.register(OnboardingTemplate)
class OnboardingTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "tenant", "active", "created_at")
    list_filter = ("tenant", "active")


@admin.register(OnboardingCase)
class OnboardingCaseAdmin(admin.ModelAdmin):
    list_display = ("employee", "template", "tenant", "start_date", "status")
    list_filter = ("tenant", "status")


admin.site.register(OnboardingTemplateTask)
admin.site.register(OnboardingTask)
admin.site.register(OnboardingDocument)
