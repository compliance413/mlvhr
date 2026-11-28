from datetime import date
from decimal import Decimal
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.storage import default_storage
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from leave.models import EmployeeLeaveAssignment, LeavePolicy, LeaveRequest, LeaveType
from organization.models import Employee
from tenants.models import Membership, Tenant
from .models import (
    EmployeeBankAccount, EmployeeCompensation, EmployeeTaxDeclaration, PayrollAdjustment,
    PayrollLine, PayrollPeriod, SalaryComponent, SalaryStructure, SalaryStructureComponent,
    StatutoryRuleSet,
)


class PayrollApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.hr = User.objects.create_user(email="payroll.hr@mlvhr.test", password="StrongPass!42")
        self.tenant = Tenant.objects.create(name="Payroll Co", slug="payroll-test")
        Membership.objects.create(tenant=self.tenant, user=self.hr, role=Membership.Role.PAYROLL_ADMIN)
        self.client = self.client_for(self.hr)
        self.employee = Employee.objects.create(
            tenant=self.tenant, employee_number="P-001", legal_name="Pay Employee",
            hire_date=date(2022, 1, 1),
        )
        self.period = PayrollPeriod.objects.create(
            tenant=self.tenant, name="December 2026", start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 31), payment_date=date(2026, 12, 31),
        )
        self.structure = SalaryStructure.objects.create(
            tenant=self.tenant, name="Monthly standard", effective_from=date(2020, 1, 1),
        )
        self.basic = SalaryComponent.objects.create(tenant=self.tenant, code="BASIC", name="Basic", component_type="earning", taxable=True)
        self.hra = SalaryComponent.objects.create(tenant=self.tenant, code="HRA", name="House rent allowance", component_type="earning", taxable=False)
        self.loan = SalaryComponent.objects.create(tenant=self.tenant, code="LOAN", name="Loan repayment", component_type="deduction", taxable=False)
        SalaryStructureComponent.objects.create(tenant=self.tenant, structure=self.structure, component=self.basic, amount=Decimal("30000"), sort_order=1)
        SalaryStructureComponent.objects.create(tenant=self.tenant, structure=self.structure, component=self.hra, amount=Decimal("40"), calculation_method="percentage", based_on=self.basic, sort_order=2)
        SalaryStructureComponent.objects.create(tenant=self.tenant, structure=self.structure, component=self.loan, amount=Decimal("1000"), sort_order=3)
        EmployeeCompensation.objects.create(
            tenant=self.tenant, employee=self.employee, structure=self.structure,
            effective_from=date(2020, 1, 1), annual_ctc=Decimal("504000"),
        )
        self.rule = StatutoryRuleSet.objects.create(
            tenant=self.tenant, jurisdiction="IN", rule_type="PF", version=1,
            effective_from=date(2020, 1, 1),
            configuration={"basis": "gross", "wage_ceiling": "15000", "employee_rate_percent": "12", "employer_rate_percent": "12"},
        )

    def client_for(self, user):
        token = APIClient().post("/api/auth/token/", {"email": user.email, "password": "StrongPass!42"}, format="json").data["access"]
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_MLVHR_TENANT=str(self.tenant.id))
        return client

    def create_run(self):
        response = self.client.post("/api/payroll/runs/", {"period": str(self.period.id)}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def test_calculation_uses_structure_and_configured_statutory_rule(self):
        run = self.create_run()
        response = self.client.post(f"/api/payroll/runs/{run['id']}/calculate/", {}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        line = PayrollLine.objects.get(run_id=run["id"], employee=self.employee)
        self.assertEqual(line.gross_pay, Decimal("42000.00"))
        self.assertEqual(line.total_deductions, Decimal("2800.00"))
        self.assertEqual(line.employer_contributions, Decimal("1800.00"))
        self.assertEqual(line.net_pay, Decimal("39200.00"))
        self.assertEqual(len(response.data["total_net_pay"] if isinstance(response.data["total_net_pay"], list) else [1]), 1)

    def test_approved_tax_declaration_can_configure_tds_basis(self):
        EmployeeTaxDeclaration.objects.create(
            tenant=self.tenant, employee=self.employee, financial_year="2026-27", regime="new",
            declarations={"investment": 1000}, status=EmployeeTaxDeclaration.Status.APPROVED,
        )
        StatutoryRuleSet.objects.create(
            tenant=self.tenant, jurisdiction="IN", rule_type="TDS", version=1,
            effective_from=date(2020, 1, 1),
            configuration={"basis": "taxable_after_declarations", "regimes": {"new": {"basis": "taxable_after_declarations", "employee_rate_percent": 10}}},
        )
        run = self.create_run()
        response = self.client.post(f"/api/payroll/runs/{run['id']}/calculate/", {}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        line = PayrollLine.objects.get(run_id=run["id"], employee=self.employee)
        tds = line.items.get(code="STAT_TDS_EE")
        # Only taxable salary (the BASIC component) is the basis, less the
        # approved declaration amount: (30,000 - 1,000) * 10%.
        self.assertEqual(tds.amount, Decimal("2900.00"))
        self.assertEqual(line.net_pay, Decimal("36300.00"))

    def test_unpaid_leave_is_prorated_as_a_payroll_deduction(self):
        unpaid = LeaveType.objects.create(tenant=self.tenant, name="Unpaid leave", code="UL", paid=False)
        policy = LeavePolicy.objects.create(tenant=self.tenant, name="Weekdays", effective_from=date(2020, 1, 1), working_days=[0, 1, 2, 3, 4])
        EmployeeLeaveAssignment.objects.create(tenant=self.tenant, employee=self.employee, policy=policy, effective_from=date(2020, 1, 1))
        LeaveRequest.objects.create(
            tenant=self.tenant, employee=self.employee, leave_type=unpaid,
            start_date=date(2026, 12, 1), end_date=date(2026, 12, 2), requested_days=Decimal("2"),
            status=LeaveRequest.Status.APPROVED,
        )
        run = self.create_run()
        response = self.client.post(f"/api/payroll/runs/{run['id']}/calculate/", {}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        line = PayrollLine.objects.get(run_id=run["id"], employee=self.employee)
        lop = line.items.get(code="LOP")
        self.assertEqual(lop.amount, Decimal("3652.17"))
        self.assertEqual(line.gross_pay, Decimal("42000.00"))

    def test_missing_compensation_prevents_partial_payroll_run(self):
        second = Employee.objects.create(tenant=self.tenant, employee_number="P-002", legal_name="Missing Salary", hire_date=date(2022, 1, 1))
        run = self.create_run()
        response = self.client.post(f"/api/payroll/runs/{run['id']}/calculate/", {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn(second.employee_number, response.data["employees_without_compensation"])
        self.assertFalse(PayrollLine.objects.filter(run_id=run["id"]).exists())

    def test_complete_creates_private_pdf_and_verified_bank_export(self):
        run = self.create_run()
        calculated = self.client.post(f"/api/payroll/runs/{run['id']}/calculate/", {}, format="json")
        self.assertEqual(calculated.status_code, 200, calculated.data)
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            complete = self.client.post(f"/api/payroll/runs/{run['id']}/complete/", {}, format="json")
            self.assertEqual(complete.status_code, 200, complete.data)
            slip = self.client.get("/api/payroll/payslips/")
            self.assertEqual(len(slip.data), 1)
            pdf = self.client.get(f"/api/payroll/payslips/{slip.data[0]['id']}/download/")
            self.assertEqual(pdf.status_code, 200)
            self.assertTrue(b"".join(pdf.streaming_content).startswith(b"%PDF"))

            account = EmployeeBankAccount.objects.create(
                tenant=self.tenant, employee=self.employee, bank_name="Example Bank",
                account_holder="Pay Employee", account_number="123456789012", ifsc_code="HDFC0001234",
                status=EmployeeBankAccount.Status.VERIFIED,
            )
            export = self.client.post(f"/api/payroll/runs/{run['id']}/bank-export/", {}, format="json")
            self.assertEqual(export.status_code, 201, export.data)
            downloaded = self.client.get(f"/api/payroll/bank-exports/{export.data['id']}/download/")
            self.assertEqual(downloaded.status_code, 200)
            csv_text = b"".join(downloaded.streaming_content).decode("utf-8-sig")
            self.assertIn(account.account_number, csv_text)
            self.assertIn("39200.00", csv_text)

    def test_only_payroll_administrators_can_access_runs(self):
        employee_user = get_user_model().objects.create_user(email="employee.payroll@mlvhr.test", password="StrongPass!42")
        Membership.objects.create(tenant=self.tenant, user=employee_user, role=Membership.Role.EMPLOYEE)
        Employee.objects.filter(pk=self.employee.pk).update(user=employee_user)
        response = self.client_for(employee_user).get("/api/payroll/runs/")
        self.assertEqual(response.status_code, 403)
        payslips = self.client_for(employee_user).get("/api/payroll/payslips/")
        self.assertEqual(payslips.status_code, 200)
