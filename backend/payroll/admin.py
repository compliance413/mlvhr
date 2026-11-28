from django.contrib import admin

from .models import (
    BankTransferExport, EmployeeBankAccount, EmployeeCompensation, EmployeeTaxDeclaration,
    PayrollAdjustment, PayrollLine, PayrollLineItem, PayrollPeriod, PayrollRun,
    Payslip, SalaryComponent, SalaryStructure, SalaryStructureComponent, StatutoryRuleSet,
)


class SalaryStructureComponentInline(admin.TabularInline):
    model = SalaryStructureComponent
    extra = 0


@admin.register(SalaryComponent)
class SalaryComponentAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "component_type", "taxable", "active", "tenant")
    list_filter = ("tenant", "component_type", "taxable", "active")


@admin.register(SalaryStructure)
class SalaryStructureAdmin(admin.ModelAdmin):
    list_display = ("name", "currency", "effective_from", "effective_to", "active", "tenant")
    list_filter = ("tenant", "active")
    inlines = [SalaryStructureComponentInline]


@admin.register(EmployeeCompensation)
class EmployeeCompensationAdmin(admin.ModelAdmin):
    list_display = ("employee", "structure", "annual_ctc", "effective_from", "effective_to", "tenant")
    list_filter = ("tenant", "structure")


@admin.register(EmployeeBankAccount)
class EmployeeBankAccountAdmin(admin.ModelAdmin):
    list_display = ("employee", "bank_name", "account_holder", "status", "tenant")
    list_filter = ("tenant", "status")
    readonly_fields = ("account_number", "ifsc_code", "created_at", "updated_at")


@admin.register(StatutoryRuleSet)
class StatutoryRuleSetAdmin(admin.ModelAdmin):
    list_display = ("rule_type", "jurisdiction", "version", "effective_from", "effective_to", "active", "tenant")
    list_filter = ("tenant", "jurisdiction", "rule_type", "active")


@admin.register(EmployeeTaxDeclaration)
class EmployeeTaxDeclarationAdmin(admin.ModelAdmin):
    list_display = ("employee", "financial_year", "regime", "status", "tenant")
    list_filter = ("tenant", "financial_year", "regime", "status")


class PayrollLineInline(admin.TabularInline):
    model = PayrollLine
    extra = 0
    readonly_fields = tuple(field.name for field in PayrollLine._meta.fields)
    can_delete = False


@admin.register(PayrollPeriod)
class PayrollPeriodAdmin(admin.ModelAdmin):
    list_display = ("name", "start_date", "end_date", "payment_date", "status", "tenant")
    list_filter = ("tenant", "status")


@admin.register(PayrollRun)
class PayrollRunAdmin(admin.ModelAdmin):
    list_display = ("period", "run_number", "status", "started_by", "completed_at", "tenant")
    list_filter = ("tenant", "status")
    inlines = [PayrollLineInline]


@admin.register(PayrollLine)
class PayrollLineAdmin(admin.ModelAdmin):
    list_display = ("employee", "run", "gross_pay", "total_deductions", "net_pay", "tenant")
    list_filter = ("tenant",)
    inlines = []
    readonly_fields = tuple(field.name for field in PayrollLine._meta.fields)


@admin.register(PayrollLineItem)
class PayrollLineItemAdmin(admin.ModelAdmin):
    list_display = ("payroll_line", "code", "name", "item_type", "amount", "taxable", "tenant")
    readonly_fields = tuple(field.name for field in PayrollLineItem._meta.fields)


@admin.register(PayrollAdjustment)
class PayrollAdjustmentAdmin(admin.ModelAdmin):
    list_display = ("employee", "period", "adjustment_type", "amount", "status", "tenant")
    list_filter = ("tenant", "status", "adjustment_type")


@admin.register(Payslip)
class PayslipAdmin(admin.ModelAdmin):
    list_display = ("payroll_line", "generated_at", "tenant")
    readonly_fields = tuple(field.name for field in Payslip._meta.fields)


@admin.register(BankTransferExport)
class BankTransferExportAdmin(admin.ModelAdmin):
    list_display = ("run", "format", "generated_at", "tenant")
    readonly_fields = tuple(field.name for field in BankTransferExport._meta.fields)
