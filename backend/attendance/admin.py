from django.contrib import admin
from .models import AttendanceRecord, EmployeeShiftAssignment, Holiday, HolidayCalendar, RegularizationRequest, Shift


@admin.register(Shift)
class ShiftAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "start_time", "end_time", "tenant")
    list_filter = ("tenant",)


@admin.register(EmployeeShiftAssignment)
class EmployeeShiftAssignmentAdmin(admin.ModelAdmin):
    list_display = ("employee", "shift", "effective_from", "effective_to", "tenant")
    list_filter = ("tenant", "shift")


class HolidayInline(admin.TabularInline):
    model = Holiday
    extra = 0


@admin.register(HolidayCalendar)
class HolidayCalendarAdmin(admin.ModelAdmin):
    list_display = ("name", "location", "tenant")
    list_filter = ("tenant",)
    inlines = [HolidayInline]


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ("employee", "work_date", "check_in_at", "check_out_at", "worked_minutes", "overtime_minutes", "tenant")
    list_filter = ("tenant", "status", "work_date")
    readonly_fields = tuple(field.name for field in AttendanceRecord._meta.fields)


@admin.register(RegularizationRequest)
class RegularizationRequestAdmin(admin.ModelAdmin):
    list_display = ("employee", "work_date", "status", "decided_by", "tenant")
    list_filter = ("tenant", "status", "work_date")
    readonly_fields = tuple(field.name for field in RegularizationRequest._meta.fields)
