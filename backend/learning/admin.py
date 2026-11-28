from django.contrib import admin

from .models import Course, LearningAssignment


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "tenant", "category", "active", "certificate_awarded")
    list_filter = ("tenant", "active", "delivery_mode", "category")
    search_fields = ("code", "title", "provider")


@admin.register(LearningAssignment)
class LearningAssignmentAdmin(admin.ModelAdmin):
    list_display = ("employee", "course", "tenant", "status", "progress", "due_date")
    list_filter = ("tenant", "status", "course")
