from django.contrib import admin
from .models import Department, Designation, Employee, EmployeeDocument, EmploymentHistory, Location


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ("employee_number", "legal_name", "tenant", "department", "designation", "status")
    list_filter = ("status", "employment_type", "tenant")
    search_fields = ("employee_number", "legal_name", "work_email")


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "tenant", "parent")
    list_filter = ("tenant",)


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "city", "state", "tenant")
    list_filter = ("tenant", "state")


@admin.register(Designation)
class DesignationAdmin(admin.ModelAdmin):
    list_display = ("title", "code", "level", "tenant")
    list_filter = ("tenant",)


@admin.register(EmploymentHistory)
class EmploymentHistoryAdmin(admin.ModelAdmin):
    list_display = ("employee", "effective_from", "effective_to", "reason")
    list_filter = ("tenant",)
    readonly_fields = tuple(field.name for field in EmploymentHistory._meta.fields)


@admin.register(EmployeeDocument)
class EmployeeDocumentAdmin(admin.ModelAdmin):
    list_display = ("display_name", "employee", "document_type", "visibility", "created_at")
    list_filter = ("tenant", "document_type", "visibility")
    readonly_fields = tuple(field.name for field in EmployeeDocument._meta.fields)
