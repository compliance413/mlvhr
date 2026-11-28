from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from attendance.models import Holiday, HolidayCalendar
from organization.models import Employee, EmployeeDocument
from tenants.models import Membership, Tenant
from .models import (
    EmployeeLeaveAssignment, LeaveBalanceTransaction, LeavePolicy,
    LeavePolicyEntitlement, LeaveRequest, LeaveType,
)


class LeaveApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.hr = User.objects.create_user(email="leave.hr@mlvhr.test", password="StrongPass!42")
        self.tenant = Tenant.objects.create(name="Leave Co", slug="leave-test")
        Membership.objects.create(tenant=self.tenant, user=self.hr, role=Membership.Role.HR_ADMIN)
        self.hr_client = self.client_for(self.hr)

    def client_for(self, user):
        token = APIClient().post("/api/auth/token/", {"email": user.email, "password": "StrongPass!42"}, format="json").data["access"]
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_MLVHR_TENANT=str(self.tenant.id))
        return client

    def create_employee(self, email, number, manager=None):
        user = get_user_model().objects.create_user(email=email, password="StrongPass!42")
        Membership.objects.create(tenant=self.tenant, user=user, role=Membership.Role.EMPLOYEE)
        employee = Employee.objects.create(
            tenant=self.tenant, user=user, employee_number=number,
            legal_name=f"{number} Employee", hire_date=date(2024, 1, 1), manager=manager,
        )
        return user, employee

    def configure_leave(self, employee, start=date(2026, 1, 1), balance=Decimal("10.00"), annual=Decimal("12.00"), frequency="monthly", carry=Decimal("0.00"), code="AL", requires_document=False):
        leave_type = LeaveType.objects.create(tenant=self.tenant, name=f"{code} Leave", code=code, requires_document=requires_document)
        policy = LeavePolicy.objects.create(
            tenant=self.tenant, name="Standard policy", effective_from=start,
            working_days=[0, 1, 2, 3, 4],
        )
        entitlement = LeavePolicyEntitlement.objects.create(
            tenant=self.tenant, policy=policy, leave_type=leave_type,
            annual_entitlement=annual, accrual_frequency=frequency, carry_forward_limit=carry,
        )
        EmployeeLeaveAssignment.objects.create(tenant=self.tenant, employee=employee, policy=policy, effective_from=start)
        if balance:
            LeaveBalanceTransaction.objects.create(
                tenant=self.tenant, employee=employee, leave_type=leave_type,
                amount=balance, transaction_type=LeaveBalanceTransaction.TransactionType.OPENING,
                effective_date=start, note="Test opening balance",
            )
        return leave_type, policy, entitlement

    def test_hr_can_create_leave_configuration_and_assignment(self):
        _, employee = self.create_employee("config.employee@mlvhr.test", "L-1")
        leave_type = self.hr_client.post("/api/leave/types/", {"name": "Personal Leave", "code": " pl ", "paid": True}, format="json")
        self.assertEqual(leave_type.status_code, 201, leave_type.data)
        self.assertEqual(leave_type.data["code"], "PL")
        policy = self.hr_client.post("/api/leave/policies/", {
            "name": "India Standard", "effective_from": "2026-01-01", "working_days": [0, 1, 2, 3, 4],
        }, format="json")
        self.assertEqual(policy.status_code, 201, policy.data)
        entitlement = self.hr_client.post("/api/leave/entitlements/", {
            "policy": policy.data["id"], "leave_type": leave_type.data["id"],
            "annual_entitlement": "12.00", "accrual_frequency": "monthly", "carry_forward_limit": "5.00",
        }, format="json")
        self.assertEqual(entitlement.status_code, 201, entitlement.data)
        assignment = self.hr_client.post("/api/leave/assignments/", {
            "employee": str(employee.id), "policy": policy.data["id"], "effective_from": "2026-01-01",
        }, format="json")
        self.assertEqual(assignment.status_code, 201, assignment.data)

    def test_accrual_command_is_idempotent_and_applies_carry_cap(self):
        _, employee = self.create_employee("accrual.employee@mlvhr.test", "L-2")
        leave_type, _, _ = self.configure_leave(
            employee, start=date(2025, 1, 1), balance=Decimal("8.00"),
            annual=Decimal("12.00"), frequency="monthly", carry=Decimal("5.00"),
        )
        call_command("accrue_leave", as_of="2026-01-01", tenant_id=str(self.tenant.id), verbosity=0)
        balance = sum(LeaveBalanceTransaction.objects.filter(employee=employee, leave_type=leave_type).values_list("amount", flat=True))
        self.assertEqual(balance, Decimal("5.00"))
        count = LeaveBalanceTransaction.objects.filter(employee=employee, leave_type=leave_type, transaction_type="accrual").count()
        self.assertEqual(count, 12)
        self.assertTrue(LeaveBalanceTransaction.objects.filter(employee=employee, transaction_type="carry_forward", amount=Decimal("-15.00")).exists())
        before = LeaveBalanceTransaction.objects.count()
        call_command("accrue_leave", as_of="2026-01-01", tenant_id=str(self.tenant.id), verbosity=0)
        self.assertEqual(LeaveBalanceTransaction.objects.count(), before)

    def test_request_counts_workdays_and_manager_approval_debits_balance(self):
        manager_user = get_user_model().objects.create_user(email="leave.manager@mlvhr.test", password="StrongPass!42")
        Membership.objects.create(tenant=self.tenant, user=manager_user, role=Membership.Role.MANAGER)
        manager = Employee.objects.create(tenant=self.tenant, user=manager_user, employee_number="LM-1", legal_name="Leave Manager", hire_date=date(2020, 1, 1))
        employee_user, employee = self.create_employee("request.employee@mlvhr.test", "L-3", manager=manager)
        leave_type, _, _ = self.configure_leave(employee)
        calendar = HolidayCalendar.objects.create(tenant=self.tenant, name="Company holidays")
        Holiday.objects.create(tenant=self.tenant, calendar=calendar, holiday_date=date(2026, 12, 7), name="Company holiday")
        submitted = self.client_for(employee_user).post("/api/leave/requests/", {
            "leave_type": str(leave_type.id), "start_date": "2026-12-04", "end_date": "2026-12-08", "reason": "Personal time",
        }, format="json")
        self.assertEqual(submitted.status_code, 201, submitted.data)
        self.assertEqual(Decimal(submitted.data["requested_days"]), Decimal("2"))
        decision = self.client_for(manager_user).post(f"/api/leave/requests/{submitted.data['id']}/decide/", {"decision": "approve"}, format="json")
        self.assertEqual(decision.status_code, 200, decision.data)
        self.assertEqual(decision.data["status"], "approved")
        self.assertEqual(sum(LeaveBalanceTransaction.objects.filter(employee=employee, leave_type=leave_type).values_list("amount", flat=True)), Decimal("8.00"))

    def test_request_rejected_when_balance_is_insufficient(self):
        employee_user, employee = self.create_employee("lowbalance.employee@mlvhr.test", "L-4")
        leave_type, _, _ = self.configure_leave(employee, balance=Decimal("1.00"))
        response = self.client_for(employee_user).post("/api/leave/requests/", {
            "leave_type": str(leave_type.id), "start_date": "2026-12-01", "end_date": "2026-12-03",
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Insufficient balance", str(response.data))

    def test_document_required_leave_needs_employee_visible_attachment(self):
        employee_user, employee = self.create_employee("document.employee@mlvhr.test", "L-7")
        leave_type, _, _ = self.configure_leave(employee, requires_document=True)
        payload = {"leave_type": str(leave_type.id), "start_date": "2026-12-01", "end_date": "2026-12-01"}
        missing = self.client_for(employee_user).post("/api/leave/requests/", payload, format="json")
        self.assertEqual(missing.status_code, 400)
        document = EmployeeDocument.objects.create(
            tenant=self.tenant, employee=employee, document_type="medical", display_name="Medical note.pdf",
            storage_key="test/private-medical.pdf", uploaded_by=employee_user,
            visibility=EmployeeDocument.Visibility.EMPLOYEE,
        )
        payload["supporting_document"] = str(document.id)
        submitted = self.client_for(employee_user).post("/api/leave/requests/", payload, format="json")
        self.assertEqual(submitted.status_code, 201, submitted.data)
        self.assertEqual(submitted.data["supporting_document_name"], "Medical note.pdf")

    def test_employee_cannot_view_other_employee_balance_or_request(self):
        user, employee = self.create_employee("scope.employee@mlvhr.test", "L-5")
        _, other = self.create_employee("scope.other@mlvhr.test", "L-6")
        leave_type, _, _ = self.configure_leave(employee)
        self.configure_leave(other, code="SICK")
        response = self.client_for(user).get("/api/leave/balances/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual({row["employee"] for row in response.data}, {str(employee.id)})
        other_request = LeaveRequest.objects.create(
            tenant=self.tenant, employee=other, leave_type=leave_type, start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 1), requested_days=Decimal("1"),
        )
        requests = self.client_for(user).get("/api/leave/requests/")
        self.assertEqual(requests.status_code, 200)
        self.assertNotIn(str(other_request.id), [str(item["id"]) for item in requests.data])
