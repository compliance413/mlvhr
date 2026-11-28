from datetime import date
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from organization.models import Employee
from tenants.models import Membership, Tenant
from .models import Course


class LearningApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.hr = User.objects.create_user(email="learning.hr@mlvhr.test", password="StrongPass!42", full_name="Learning HR")
        self.manager = User.objects.create_user(email="learning.manager@mlvhr.test", password="StrongPass!42", full_name="Learning Manager")
        self.employee_user = User.objects.create_user(email="learner@mlvhr.test", password="StrongPass!42", full_name="Learner One")
        self.other_user = User.objects.create_user(email="learner.other@mlvhr.test", password="StrongPass!42", full_name="Learner Two")
        self.tenant = Tenant.objects.create(name="Learning Co", slug="learning-test")
        Membership.objects.create(tenant=self.tenant, user=self.hr, role=Membership.Role.HR_ADMIN)
        Membership.objects.create(tenant=self.tenant, user=self.manager, role=Membership.Role.MANAGER)
        Membership.objects.create(tenant=self.tenant, user=self.employee_user, role=Membership.Role.EMPLOYEE)
        Membership.objects.create(tenant=self.tenant, user=self.other_user, role=Membership.Role.EMPLOYEE)
        self.manager_employee = Employee.objects.create(tenant=self.tenant, user=self.manager, employee_number="LM-01", legal_name="Learning Manager", hire_date=date(2020, 1, 1))
        self.employee = Employee.objects.create(tenant=self.tenant, user=self.employee_user, employee_number="L-001", legal_name="Learner One", manager=self.manager_employee, hire_date=date(2025, 1, 1))
        self.other_employee = Employee.objects.create(tenant=self.tenant, user=self.other_user, employee_number="L-002", legal_name="Learner Two", hire_date=date(2025, 1, 1))
        self.hr_client = self.client_for(self.hr)
        self.manager_client = self.client_for(self.manager)
        self.employee_client = self.client_for(self.employee_user)
        self.other_client = self.client_for(self.other_user)

    def client_for(self, user):
        token = APIClient().post("/api/auth/token/", {"email": user.email, "password": "StrongPass!42"}, format="json").data["access"]
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_MLVHR_TENANT=str(self.tenant.id))
        return client

    def create_course(self):
        response = self.hr_client.post("/api/learning/courses/", {
            "code": "sec-101", "title": "Secure coding basics", "category": "Security",
            "duration_hours": "3.5", "delivery_mode": "self_paced", "certificate_awarded": True,
            "description": "Security fundamentals for engineers.",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def test_course_assignment_progress_completion_and_certificate(self):
        course = self.create_course()
        self.assertEqual(course["code"], "SEC-101")
        assigned = self.hr_client.post("/api/learning/assignments/", {
            "course": course["id"], "employee": str(self.employee.id), "due_date": "2027-01-31",
        }, format="json")
        self.assertEqual(assigned.status_code, 201, assigned.data)
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            progress = self.employee_client.post(f"/api/learning/assignments/{assigned.data['id']}/progress/", {"progress": 60}, format="json")
            self.assertEqual(progress.status_code, 200, progress.data)
            self.assertEqual(progress.data["status"], "in_progress")
            completed = self.employee_client.post(f"/api/learning/assignments/{assigned.data['id']}/complete/", {"score": "92.5"}, format="json")
            self.assertEqual(completed.status_code, 200, completed.data)
            self.assertEqual(completed.data["progress"], 100)
            self.assertTrue(completed.data["certificate_available"])
            downloaded = self.employee_client.get(f"/api/learning/assignments/{assigned.data['id']}/certificate/")
            self.assertEqual(downloaded.status_code, 200)
            self.assertTrue(b"".join(downloaded.streaming_content).startswith(b"%PDF"))
            denied = self.other_client.get(f"/api/learning/assignments/{assigned.data['id']}/certificate/")
            self.assertEqual(denied.status_code, 404)

    def test_manager_can_assign_only_to_direct_reports(self):
        course = self.create_course()
        assigned = self.manager_client.post("/api/learning/assignments/", {"course": course["id"], "employee": str(self.employee.id)}, format="json")
        self.assertEqual(assigned.status_code, 201, assigned.data)
        denied = self.manager_client.post("/api/learning/assignments/", {"course": course["id"], "employee": str(self.other_employee.id)}, format="json")
        self.assertEqual(denied.status_code, 403)

    def test_employee_cannot_create_courses_or_assignments(self):
        course = self.create_course()
        denied_course = self.employee_client.post("/api/learning/courses/", {"code": "X", "title": "No"}, format="json")
        denied_assignment = self.employee_client.post("/api/learning/assignments/", {"course": course["id"], "employee": str(self.employee.id)}, format="json")
        self.assertEqual(denied_course.status_code, 403)
        self.assertEqual(denied_assignment.status_code, 403)

    def test_foreign_tenant_course_and_employee_are_rejected(self):
        course = self.create_course()
        other_tenant = Tenant.objects.create(name="Other Learning Co", slug="other-learning")
        foreign = Employee.objects.create(tenant=other_tenant, employee_number="OUT-1", legal_name="Outsider", hire_date=date(2024, 1, 1))
        response = self.hr_client.post("/api/learning/assignments/", {"course": course["id"], "employee": str(foreign.id)}, format="json")
        self.assertEqual(response.status_code, 400)
        foreign_course = Course.objects.create(tenant=other_tenant, code="EXT-1", title="External", created_by=self.hr)
        response = self.hr_client.post("/api/learning/assignments/", {"course": str(foreign_course.id), "employee": str(self.employee.id)}, format="json")
        self.assertEqual(response.status_code, 400)
