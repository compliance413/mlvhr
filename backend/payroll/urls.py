from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    BankTransferExportViewSet, EmployeeBankAccountViewSet, EmployeeCompensationViewSet,
    EmployeeTaxDeclarationViewSet, PayrollAdjustmentViewSet, PayrollLinesViewSet,
    PayrollPeriodViewSet, PayrollRunViewSet, PayslipViewSet, SalaryComponentViewSet,
    SalaryStructureComponentViewSet, SalaryStructureViewSet, StatutoryRuleSetViewSet,
)

router = DefaultRouter()
router.register("components", SalaryComponentViewSet, basename="payroll-component")
router.register("structures", SalaryStructureViewSet, basename="payroll-structure")
router.register("structure-components", SalaryStructureComponentViewSet, basename="payroll-structure-component")
router.register("compensations", EmployeeCompensationViewSet, basename="payroll-compensation")
router.register("bank-accounts", EmployeeBankAccountViewSet, basename="payroll-bank-account")
router.register("statutory-rules", StatutoryRuleSetViewSet, basename="payroll-statutory-rule")
router.register("tax-declarations", EmployeeTaxDeclarationViewSet, basename="payroll-tax-declaration")
router.register("periods", PayrollPeriodViewSet, basename="payroll-period")
router.register("runs", PayrollRunViewSet, basename="payroll-run")
router.register("adjustments", PayrollAdjustmentViewSet, basename="payroll-adjustment")
router.register("lines", PayrollLinesViewSet, basename="payroll-line")
router.register("payslips", PayslipViewSet, basename="payroll-payslip")
router.register("bank-exports", BankTransferExportViewSet, basename="payroll-bank-export")

urlpatterns = [path("", include(router.urls))]
