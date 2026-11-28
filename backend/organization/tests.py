from datetime import date
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from tenants.models import Membership, Tenant
from .models import Department, Employee, EmploymentHistory


class OrganizationApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.hr = User.objects.create_user(email="hr@mlvhr.test", password="StrongPass!42", full_name="HR Admin")
        self.tenant = Tenant.objects.create(name="Acme India", slug="acme-org-test")
        Membership.objects.create(tenant=self.tenant, user=self.hr, role=Membership.Role.HR_ADMIN)
        token_response = APIClient().post("/api/auth/token/", {"email": self.hr.email, "password": "StrongPass!42"}, format="json")
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_response.data['access']}", HTTP_X_MLVHR_TENANT=str(self.tenant.id))

    def test_department_and_employee_create_history(self):
        department_response = self.client.post("/api/organization/departments/", {"name": "Engineering", "code": " eng "}, format="json")
        self.assertEqual(department_response.status_code, 201, department_response.data)
        self.assertEqual(department_response.data["code"], "ENG")
        employee_response = self.client.post("/api/organization/employees/", {
            "employee_number": "E-001", "legal_name": "Asha Rao", "hire_date": "2025-04-01",
            "department": department_response.data["id"], "employment_type": "full_time",
        }, format="json")
        self.assertEqual(employee_response.status_code, 201, employee_response.data)
        employee = Employee.objects.get(employee_number="E-001")
        self.assertEqual(employee.tenant, self.tenant)
        history_response = self.client.get(f"/api/organization/employees/{employee.id}/history/")
        self.assertEqual(history_response.status_code, 200)
        self.assertEqual(len(history_response.data), 1)
        self.assertEqual(history_response.data[0]["department_name"], "Engineering")

    def test_foreign_tenant_department_rejected(self):
        other_tenant = Tenant.objects.create(name="Other Co", slug="other-org-test")
        foreign_department = Department.objects.create(tenant=other_tenant, name="Private", code="PRIV")
        response = self.client.post("/api/organization/employees/", {
            "employee_number": "E-002", "legal_name": "Asha Rao", "hire_date": "2025-04-01",
            "department": str(foreign_department.id),
        }, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("department", response.data)

    def test_manager_sees_self_and_direct_reports_only(self):
        User = get_user_model()
        manager_user = User.objects.create_user(email="manager@mlvhr.test", password="StrongPass!42")
        Membership.objects.create(tenant=self.tenant, user=manager_user, role=Membership.Role.MANAGER)
        manager = Employee.objects.create(tenant=self.tenant, user=manager_user, employee_number="M-1", legal_name="Mira Manager", hire_date=date(2020, 1, 1))
        report = Employee.objects.create(tenant=self.tenant, employee_number="R-1", legal_name="Ravi Report", manager=manager, hire_date=date(2024, 1, 1))
        Employee.objects.create(tenant=self.tenant, employee_number="X-1", legal_name="Xena Other", hire_date=date(2024, 1, 1))
        token = APIClient().post("/api/auth/token/", {"email": manager_user.email, "password": "StrongPass!42"}, format="json").data["access"]
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_MLVHR_TENANT=str(self.tenant.id))
        response = client.get("/api/organization/employees/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual({row["id"] for row in response.data}, {str(manager.id), str(report.id)})

    def test_employee_role_sees_own_profile_only(self):
        User = get_user_model()
        employee_user = User.objects.create_user(email="employee@mlvhr.test", password="StrongPass!42")
        Membership.objects.create(tenant=self.tenant, user=employee_user, role=Membership.Role.EMPLOYEE)
        mine = Employee.objects.create(tenant=self.tenant, user=employee_user, employee_number="SELF-1", legal_name="Self Employee", hire_date=date(2025, 1, 1))
        Employee.objects.create(tenant=self.tenant, employee_number="OTHER-1", legal_name="Other Employee", hire_date=date(2025, 1, 1))
        token = APIClient().post("/api/auth/token/", {"email": employee_user.email, "password": "StrongPass!42"}, format="json").data["access"]
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_MLVHR_TENANT=str(self.tenant.id))
        response = client.get("/api/organization/employees/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.data], [str(mine.id)])

    def test_assignment_change_appends_employment_history(self):
        first = Department.objects.create(tenant=self.tenant, name="Operations", code="OPS")
        second = Department.objects.create(tenant=self.tenant, name="Finance", code="FIN")
        created = self.client.post("/api/organization/employees/", {
            "employee_number": "H-1", "legal_name": "Harish Patel", "hire_date": "2022-01-01", "department": str(first.id),
        }, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        changed = self.client.patch(f"/api/organization/employees/{created.data['id']}/", {"department": str(second.id)}, format="json")
        self.assertEqual(changed.status_code, 200, changed.data)
        history = EmploymentHistory.objects.filter(employee_id=created.data["id"]).order_by("effective_from")
        self.assertEqual(history.count(), 2)
        self.assertEqual(history.last().department_name, "Finance")

    def test_document_upload_and_private_download(self):
        employee = Employee.objects.create(tenant=self.tenant, employee_number="D-1", legal_name="Devi Rao", hire_date=date(2025, 1, 1))
        content = b"%PDF-1.4 MLVHR private test document"
        upload = SimpleUploadedFile("identity.pdf", content, content_type="application/pdf")
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(f"/api/organization/employees/{employee.id}/documents/", {
                "document_type": "identity", "display_name": "Identity proof.pdf", "visibility": "employee", "file": upload,
            }, format="multipart")
            self.assertEqual(response.status_code, 201, response.data)
            self.assertNotIn("private_uploads", response.data["storage_key"])
            download = self.client.get(f"/api/organization/employees/{employee.id}/documents/{response.data['id']}/download/")
            self.assertEqual(download.status_code, 200)
            self.assertEqual(b"".join(download.streaming_content), content)

    def test_sensitive_profile_fields_are_encrypted_in_database(self):
        employee = Employee.objects.create(
            tenant=self.tenant, employee_number="P-1", legal_name="Pia Sharma", hire_date=date(2025, 1, 1),
            phone="+91-9876543210", address="15 Example Road", date_of_birth=date(1995, 6, 12),
        )
        with connection.cursor() as cursor:
            db_employee_id = Employee._meta.pk.get_db_prep_value(employee.id, connection)
            cursor.execute("SELECT phone, address, date_of_birth FROM organization_employee WHERE id = %s", [db_employee_id])
            raw_phone, raw_address, raw_dob = cursor.fetchone()
        self.assertNotIn("9876543210", raw_phone)
        self.assertNotIn("Example Road", raw_address)
        self.assertNotIn("1995-06-12", raw_dob)
        employee.refresh_from_db()
        self.assertEqual(employee.phone, "+91-9876543210")
        self.assertEqual(employee.address, "15 Example Road")
        self.assertEqual(employee.date_of_birth, date(1995, 6, 12))

    def test_employee_can_upload_private_document_to_own_profile(self):
        User = get_user_model()
        employee_user = User.objects.create_user(email="document.owner@mlvhr.test", password="StrongPass!42")
        Membership.objects.create(tenant=self.tenant, user=employee_user, role=Membership.Role.EMPLOYEE)
        employee = Employee.objects.create(
            tenant=self.tenant, user=employee_user, employee_number="DOC-1",
            legal_name="Document Owner", hire_date=date(2025, 1, 1),
        )
        token = APIClient().post("/api/auth/token/", {"email": employee_user.email, "password": "StrongPass!42"}, format="json").data["access"]
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_MLVHR_TENANT=str(self.tenant.id))
        upload = SimpleUploadedFile("proof.pdf", b"%PDF-1.4 employee attachment", content_type="application/pdf")
        response = client.post(f"/api/organization/employees/{employee.id}/documents/", {
            "document_type": "identity", "display_name": "Proof.pdf", "file": upload,
        }, format="multipart")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["visibility"], "employee")
        listed = client.get(f"/api/organization/employees/{employee.id}/documents/")
        self.assertEqual(len(listed.data), 1)

    def test_employee_profile_change_requires_hr_review_and_applies_allowed_fields(self):
        User = get_user_model()
        employee_user = User.objects.create_user(email="profile.owner@mlvhr.test", password="StrongPass!42")
        Membership.objects.create(tenant=self.tenant, user=employee_user, role=Membership.Role.EMPLOYEE)
        employee = Employee.objects.create(tenant=self.tenant, user=employee_user, employee_number="SELF-2", legal_name="Self Service", hire_date=date(2024, 1, 1))
        token = APIClient().post("/api/auth/token/", {"email": employee_user.email, "password": "StrongPass!42"}, format="json").data["access"]
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_MLVHR_TENANT=str(self.tenant.id))
        response = client.post("/api/organization/profile-change-requests/", {
            "requested_changes": {"preferred_name": "Sia", "phone": "+91-9000000000", "date_of_birth": "1999-03-14"},
            "reason": "Updated contact details",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(employee.profile_change_requests.get().status, "pending")
        self.assertEqual(client.post(f"/api/organization/profile-change-requests/{response.data['id']}/decide/", {"decision": "approve"}, format="json").status_code, 403)
        reviewed = self.client.post(f"/api/organization/profile-change-requests/{response.data['id']}/decide/", {"decision": "approve", "review_note": "Verified"}, format="json")
        self.assertEqual(reviewed.status_code, 200, reviewed.data)
        employee.refresh_from_db()
        self.assertEqual(employee.preferred_name, "Sia")
        self.assertEqual(employee.date_of_birth, date(1999, 3, 14))
        self.assertEqual(reviewed.data["status"], "approved")

    def test_profile_change_request_rejects_hr_controlled_fields(self):
        User = get_user_model()
        employee_user = User.objects.create_user(email="profile.fields@mlvhr.test", password="StrongPass!42")
        Membership.objects.create(tenant=self.tenant, user=employee_user, role=Membership.Role.EMPLOYEE)
        Employee.objects.create(tenant=self.tenant, user=employee_user, employee_number="SELF-3", legal_name="Self Fields", hire_date=date(2024, 1, 1))
        token = APIClient().post("/api/auth/token/", {"email": employee_user.email, "password": "StrongPass!42"}, format="json").data["access"]
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_MLVHR_TENANT=str(self.tenant.id))
        response = client.post("/api/organization/profile-change-requests/", {"requested_changes": {"status": "exited"}}, format="json")
        self.assertEqual(response.status_code, 400)
