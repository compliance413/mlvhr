from datetime import date, datetime, time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from organization.models import Employee
from tenants.models import Membership, Tenant
from .models import AttendanceRecord, EmployeeShiftAssignment, Shift


class AttendanceApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.hr = User.objects.create_user(email="attendance.hr@mlvhr.test", password="StrongPass!42")
        self.tenant = Tenant.objects.create(name="Attendance Co", slug="attendance-test")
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

    def test_shift_and_assignment_are_company_scoped(self):
        user, employee = self.create_employee("shift.user@mlvhr.test", "S-1")
        shift_response = self.hr_client.post("/api/attendance/shifts/", {
            "name": "Day shift", "code": " day ", "start_time": "09:00", "end_time": "17:00", "break_minutes": 30,
        }, format="json")
        self.assertEqual(shift_response.status_code, 201, shift_response.data)
        self.assertEqual(shift_response.data["code"], "DAY")
        assignment = self.hr_client.post("/api/attendance/shift-assignments/", {
            "employee": str(employee.id), "shift": shift_response.data["id"], "effective_from": "2026-01-01",
        }, format="json")
        self.assertEqual(assignment.status_code, 201, assignment.data)
        self.assertEqual(assignment.data["employee_name"], employee.legal_name)

    def test_employee_check_in_and_out_calculates_overtime(self):
        user, employee = self.create_employee("clock.user@mlvhr.test", "C-1")
        shift = Shift.objects.create(
            tenant=self.tenant, name="Standard day", code="STANDARD", start_time=time(9), end_time=time(17), break_minutes=30,
        )
        EmployeeShiftAssignment.objects.create(tenant=self.tenant, employee=employee, shift=shift, effective_from=date(2020, 1, 1))
        client = self.client_for(user)
        work_date = timezone.localdate()
        tz = timezone.get_current_timezone()
        check_in_at = timezone.make_aware(datetime.combine(work_date, time(9)), tz)
        check_out_at = timezone.make_aware(datetime.combine(work_date, time(18)), tz)
        with patch("attendance.views.timezone.now", return_value=check_in_at):
            check_in = client.post("/api/attendance/records/check-in/", {}, format="json")
        self.assertEqual(check_in.status_code, 201, check_in.data)
        self.assertEqual(check_in.data["status"], AttendanceRecord.Status.IN_PROGRESS)
        with patch("attendance.views.timezone.now", return_value=check_out_at):
            check_out = client.post("/api/attendance/records/check-out/", {}, format="json")
        self.assertEqual(check_out.status_code, 200, check_out.data)
        self.assertEqual(check_out.data["worked_minutes"], 510)
        self.assertEqual(check_out.data["overtime_minutes"], 60)

    def test_employee_cannot_view_other_employee_attendance(self):
        user, own_employee = self.create_employee("own.user@mlvhr.test", "OWN-1")
        _, other_employee = self.create_employee("other.user@mlvhr.test", "OTHER-1")
        AttendanceRecord.objects.create(tenant=self.tenant, employee=own_employee, work_date=date(2026, 1, 1))
        AttendanceRecord.objects.create(tenant=self.tenant, employee=other_employee, work_date=date(2026, 1, 1))
        response = self.client_for(user).get("/api/attendance/records/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["employee"] for row in response.data], [own_employee.id])

    def test_manager_approval_applies_regularized_attendance(self):
        manager_user = get_user_model().objects.create_user(email="manager.attendance@mlvhr.test", password="StrongPass!42")
        Membership.objects.create(tenant=self.tenant, user=manager_user, role=Membership.Role.MANAGER)
        manager = Employee.objects.create(tenant=self.tenant, user=manager_user, employee_number="M-ATT", legal_name="Manager", hire_date=date(2020, 1, 1))
        employee_user, employee = self.create_employee("report.attendance@mlvhr.test", "R-ATT", manager=manager)
        work_date = date(2026, 11, 20)
        tz = timezone.get_current_timezone()
        check_in = timezone.make_aware(datetime.combine(work_date, time(9)), tz).isoformat()
        check_out = timezone.make_aware(datetime.combine(work_date, time(17, 30)), tz).isoformat()
        submitted = self.client_for(employee_user).post("/api/attendance/regularizations/", {
            "work_date": work_date.isoformat(), "requested_check_in": check_in,
            "requested_check_out": check_out, "reason": "Forgot to check in on arrival",
        }, format="json")
        self.assertEqual(submitted.status_code, 201, submitted.data)
        decision = self.client_for(manager_user).post(f"/api/attendance/regularizations/{submitted.data['id']}/decide/", {
            "decision": "approve", "note": "Confirmed by manager",
        }, format="json")
        self.assertEqual(decision.status_code, 200, decision.data)
        self.assertEqual(decision.data["status"], "approved")
        record = AttendanceRecord.objects.get(employee=employee, work_date=work_date)
        self.assertEqual(record.source, AttendanceRecord.Source.REGULARIZATION)
        self.assertEqual(record.status, AttendanceRecord.Status.REGULARIZED)
        self.assertEqual(record.worked_minutes, 510)

    def test_regularization_rejects_other_tenant_employee_ids(self):
        other_tenant = Tenant.objects.create(name="Other Attendance Co", slug="attendance-other")
        other_user = get_user_model().objects.create_user(email="outsider@mlvhr.test", password="StrongPass!42")
        Membership.objects.create(tenant=other_tenant, user=other_user, role=Membership.Role.EMPLOYEE)
        foreign = Employee.objects.create(tenant=other_tenant, user=other_user, employee_number="F-1", legal_name="Foreign", hire_date=date(2024, 1, 1))
        response = self.client_for(self.hr).post("/api/attendance/shift-assignments/", {
            "employee": str(foreign.id), "shift": str(Shift.objects.create(tenant=self.tenant, name="Day", code="DAY", start_time=time(9), end_time=time(17)).id),
            "effective_from": "2026-01-01",
        }, format="json")
        self.assertEqual(response.status_code, 400)
