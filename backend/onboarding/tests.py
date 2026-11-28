from datetime import date
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from organization.models import Employee
from tenants.models import Membership, Tenant
from .models import OnboardingCase, OnboardingTask, OnboardingTemplate, OnboardingTemplateTask


class OnboardingApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.hr = User.objects.create_user(email="onboarding.hr@mlvhr.test", password="StrongPass!42", full_name="HR Partner")
        self.employee_user = User.objects.create_user(email="new.joiner@mlvhr.test", password="StrongPass!42", full_name="New Joiner")
        self.tenant = Tenant.objects.create(name="Onboard Co", slug="onboard-test")
        Membership.objects.create(tenant=self.tenant, user=self.hr, role=Membership.Role.HR_ADMIN)
        Membership.objects.create(tenant=self.tenant, user=self.employee_user, role=Membership.Role.EMPLOYEE)
        self.employee = Employee.objects.create(tenant=self.tenant, user=self.employee_user, employee_number="N-001", legal_name="New Joiner", hire_date=date(2026, 12, 1))
        self.hr_client = self.client_for(self.hr)
        self.employee_client = self.client_for(self.employee_user)
        self.template = OnboardingTemplate.objects.create(tenant=self.tenant, name="Standard joiner")
        self.task_template = OnboardingTemplateTask.objects.create(
            tenant=self.tenant, template=self.template, title="Read team handbook", task_type="induction",
            assigned_role="employee", due_offset_days=4, sort_order=1,
        )

    def client_for(self, user):
        token = APIClient().post("/api/auth/token/", {"email": user.email, "password": "StrongPass!42"}, format="json").data["access"]
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_MLVHR_TENANT=str(self.tenant.id))
        return client

    def create_case(self):
        response = self.hr_client.post("/api/onboarding/cases/", {
            "employee": str(self.employee.id), "template": str(self.template.id), "start_date": "2026-12-01",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def test_case_creation_copies_template_tasks_and_employee_can_complete(self):
        case = self.create_case()
        task = OnboardingTask.objects.get(onboarding_case_id=case["id"])
        self.assertEqual(task.title, self.task_template.title)
        self.assertEqual(task.due_date, date(2026, 12, 5))
        self.assertEqual(task.assigned_to, self.employee_user)
        duplicate = self.hr_client.post("/api/onboarding/cases/", {
            "employee": str(self.employee.id), "template": str(self.template.id), "start_date": "2026-12-01",
        }, format="json")
        self.assertEqual(duplicate.status_code, 400)
        visible = self.employee_client.get("/api/onboarding/tasks/")
        self.assertEqual(len(visible.data), 1)
        completed = self.employee_client.post(f"/api/onboarding/tasks/{task.id}/complete/", {}, format="json")
        self.assertEqual(completed.status_code, 200, completed.data)
        self.assertEqual(OnboardingCase.objects.get(pk=case["id"]).status, OnboardingCase.Status.COMPLETED)

    def test_employee_document_upload_private_download_and_hr_review(self):
        case = self.create_case()
        upload = SimpleUploadedFile("pan.pdf", b"%PDF-1.4 onboarding proof", content_type="application/pdf")
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            uploaded = self.employee_client.post("/api/onboarding/documents/", {
                "onboarding_case": case["id"], "document_type": "PAN", "display_name": "PAN proof.pdf", "file": upload,
            }, format="multipart")
            self.assertEqual(uploaded.status_code, 201, uploaded.data)
            self.assertEqual(uploaded.data["status"], "pending")
            downloaded = self.employee_client.get(f"/api/onboarding/documents/{uploaded.data['id']}/download/")
            self.assertEqual(downloaded.status_code, 200)
            self.assertTrue(b"".join(downloaded.streaming_content).startswith(b"%PDF"))
            reviewed = self.hr_client.post(f"/api/onboarding/documents/{uploaded.data['id']}/review/", {"decision": "accept", "review_note": "Verified"}, format="json")
            self.assertEqual(reviewed.status_code, 200, reviewed.data)
            self.assertEqual(reviewed.data["status"], "accepted")

    def test_employee_cannot_start_cases_or_manage_templates(self):
        response = self.employee_client.post("/api/onboarding/cases/", {"employee": str(self.employee.id), "template": str(self.template.id), "start_date": "2026-12-01"}, format="json")
        self.assertEqual(response.status_code, 403)
        templates = self.employee_client.post("/api/onboarding/templates/", {"name": "Unauthorized"}, format="json")
        self.assertEqual(templates.status_code, 403)

    def test_foreign_tenant_employee_is_rejected(self):
        other_tenant = Tenant.objects.create(name="Other Onboard Co", slug="other-onboard")
        foreign = Employee.objects.create(tenant=other_tenant, employee_number="X-001", legal_name="Outside Employee", hire_date=date(2026, 1, 1))
        response = self.hr_client.post("/api/onboarding/cases/", {"employee": str(foreign.id), "template": str(self.template.id), "start_date": "2026-12-01"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("employee", response.data)
