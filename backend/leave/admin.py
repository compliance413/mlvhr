from django.contrib import admin
from .models import (
    EmployeeLeaveAssignment, LeaveBalanceTransaction, LeavePolicy,
    LeavePolicyEntitlement, LeaveRequest, LeaveType,
)


class LeavePolicyEntitlementInline(admin.TabularInline):
    model = LeavePolicyEntitlement
    extra = 0


@admin.register(LeaveType)
class LeaveTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "paid", "requires_document", "active", "tenant")
    list_filter = ("tenant", "paid", "active")


@admin.register(LeavePolicy)
class LeavePolicyAdmin(admin.ModelAdmin):
    list_display = ("name", "effective_from", "effective_to", "active", "tenant")
    list_filter = ("tenant", "active")
    inlines = [LeavePolicyEntitlementInline]


@admin.register(EmployeeLeaveAssignment)
class EmployeeLeaveAssignmentAdmin(admin.ModelAdmin):
    list_display = ("employee", "policy", "effective_from", "effective_to", "tenant")
    list_filter = ("tenant", "policy")


@admin.register(LeaveBalanceTransaction)
class LeaveBalanceTransactionAdmin(admin.ModelAdmin):
    list_display = ("employee", "leave_type", "amount", "transaction_type", "effective_date", "tenant")
    list_filter = ("tenant", "transaction_type", "leave_type")
    readonly_fields = tuple(field.name for field in LeaveBalanceTransaction._meta.fields)


@admin.register(LeaveRequest)
class LeaveRequestAdmin(admin.ModelAdmin):
    list_display = ("employee", "leave_type", "start_date", "end_date", "requested_days", "status", "tenant")
    list_filter = ("tenant", "status", "leave_type")
    readonly_fields = tuple(field.name for field in LeaveRequest._meta.fields)
