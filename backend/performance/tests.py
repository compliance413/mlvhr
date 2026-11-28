from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from organization.models import Employee
from tenants.models import Membership, Tenant
from .models import PerformanceReview


class PerformanceApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.hr = User.objects.create_user(email="performance.hr@mlvhr.test", password="StrongPass!42", full_name="HR Partner")
        self.manager = User.objects.create_user(email="performance.manager@mlvhr.test", password="StrongPass!42", full_name="Mina Manager")
        self.employee_user = User.objects.create_user(email="performance.employee@mlvhr.test", password="StrongPass!42", full_name="Asha Employee")
        self.peer = User.objects.create_user(email="performance.peer@mlvhr.test", password="StrongPass!42", full_name="Peer Reviewer")
        self.tenant = Tenant.objects.create(name="Performance Co", slug="performance-test")
        Membership.objects.create(tenant=self.tenant, user=self.hr, role=Membership.Role.HR_ADMIN)
        Membership.objects.create(tenant=self.tenant, user=self.manager, role=Membership.Role.MANAGER)
        Membership.objects.create(tenant=self.tenant, user=self.employee_user, role=Membership.Role.EMPLOYEE)
        Membership.objects.create(tenant=self.tenant, user=self.peer, role=Membership.Role.EMPLOYEE)
        self.manager_employee = Employee.objects.create(tenant=self.tenant, user=self.manager, employee_number="M-01", legal_name="Mina Manager", hire_date=date(2020, 1, 1))
        self.employee = Employee.objects.create(tenant=self.tenant, user=self.employee_user, employee_number="E-01", legal_name="Asha Employee", manager=self.manager_employee, hire_date=date(2024, 1, 1))
        self.hr_client = self.client_for(self.hr)
        self.manager_client = self.client_for(self.manager)
        self.employee_client = self.client_for(self.employee_user)
        self.peer_client = self.client_for(self.peer)

    def client_for(self, user):
        token = APIClient().post("/api/auth/token/", {"email": user.email, "password": "StrongPass!42"}, format="json").data["access"]
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_MLVHR_TENANT=str(self.tenant.id))
        return client

    def create_open_cycle(self):
        response = self.hr_client.post("/api/performance/cycles/", {
            "name": "FY 2026-27 Review", "start_date": "2026-04-01", "end_date": "2027-03-31",
            "self_review_due": "2027-03-10", "manager_review_due": "2027-03-25",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        cycle = response.data
        opened = self.hr_client.post(f"/api/performance/cycles/{cycle['id']}/open/", {}, format="json")
        self.assertEqual(opened.status_code, 200, opened.data)
        initialized = self.hr_client.post(f"/api/performance/cycles/{cycle['id']}/initialize/", {}, format="json")
        self.assertEqual(initialized.status_code, 200, initialized.data)
        return cycle

    def test_cycle_initializes_self_and_manager_reviews_with_scoped_workflow(self):
        cycle = self.create_open_cycle()
        reviews = list(PerformanceReview.objects.filter(cycle_id=cycle["id"], employee=self.employee))
        self.assertEqual(len(reviews), 2)
        self_review = next(item for item in reviews if item.review_type == "self")
        manager_review = next(item for item in reviews if item.review_type == "manager")
        self.assertEqual(self_review.reviewer, self.employee_user)
        self.assertEqual(manager_review.reviewer, self.manager)

        saved = self.employee_client.patch(f"/api/performance/reviews/{self_review.id}/", {"self_reflection": "Delivered the launch plan."}, format="json")
        self.assertEqual(saved.status_code, 200, saved.data)
        submitted = self.employee_client.post(f"/api/performance/reviews/{self_review.id}/submit/", {}, format="json")
        self.assertEqual(submitted.status_code, 200, submitted.data)

        manager_saved = self.manager_client.patch(f"/api/performance/reviews/{manager_review.id}/", {"manager_feedback": "Strong execution.", "rating": "4.5"}, format="json")
        self.assertEqual(manager_saved.status_code, 200, manager_saved.data)
        manager_submitted = self.manager_client.post(f"/api/performance/reviews/{manager_review.id}/submit/", {}, format="json")
        self.assertEqual(manager_submitted.status_code, 200, manager_submitted.data)
        own_reviews = self.employee_client.get("/api/performance/reviews/").data
        employee_manager_view = next(item for item in own_reviews if item["review_type"] == "manager")
        self.assertNotIn("rating", employee_manager_view)
        approved = self.hr_client.post(f"/api/performance/reviews/{manager_review.id}/approve/", {}, format="json")
        self.assertEqual(approved.status_code, 200, approved.data)
        own_reviews = self.employee_client.get("/api/performance/reviews/").data
        employee_manager_view = next(item for item in own_reviews if item["review_type"] == "manager")
        self.assertEqual(str(employee_manager_view["rating"]), "4.5")

    def test_goal_progress_and_foreign_tenant_validation(self):
        cycle = self.create_open_cycle()
        created = self.employee_client.post("/api/performance/goals/", {
            "cycle": cycle["id"], "employee": str(self.employee.id), "title": "Improve release quality", "success_measure": "Reduce escaped defects", "progress": 20, "weight": 40,
        }, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        progress = self.employee_client.patch(f"/api/performance/goals/{created.data['id']}/", {"progress": 65}, format="json")
        self.assertEqual(progress.status_code, 200, progress.data)
        self.assertEqual(progress.data["progress"], 65)
        invalid = self.employee_client.patch(f"/api/performance/goals/{created.data['id']}/", {"progress": 101}, format="json")
        self.assertEqual(invalid.status_code, 400)
        other = Tenant.objects.create(name="Other Performance Co", slug="other-performance")
        foreign_employee = Employee.objects.create(tenant=other, employee_number="X-1", legal_name="Other", hire_date=date(2024, 1, 1))
        foreign_goal = self.hr_client.post("/api/performance/goals/", {"cycle": cycle["id"], "employee": str(foreign_employee.id), "title": "Foreign"}, format="json")
        self.assertEqual(foreign_goal.status_code, 400)

    def test_360_feedback_request_can_only_be_answered_by_assignee(self):
        cycle = self.create_open_cycle()
        manager_review = PerformanceReview.objects.get(cycle_id=cycle["id"], employee=self.employee, review_type="manager")
        requested = self.manager_client.post("/api/performance/feedback-requests/", {
            "review": str(manager_review.id), "requested_from": str(self.peer.id), "due_date": "2027-03-20", "anonymous": True,
        }, format="json")
        self.assertEqual(requested.status_code, 201, requested.data)
        denied = self.employee_client.post(f"/api/performance/feedback-requests/{requested.data['id']}/respond/", {"strengths": "Good"}, format="json")
        self.assertEqual(denied.status_code, 404)
        responded = self.peer_client.post(f"/api/performance/feedback-requests/{requested.data['id']}/respond/", {
            "rating": "4.0", "strengths": "Shares context early.", "development_areas": "Could delegate more.",
        }, format="json")
        self.assertEqual(responded.status_code, 201, responded.data)
        self.assertEqual(responded.data["requested_from_label"], "Anonymous peer")
        self.assertEqual(responded.data["feedback"]["strengths"], "Shares context early.")

    def test_employee_cannot_create_review_cycle(self):
        response = self.employee_client.post("/api/performance/cycles/", {"name": "No access", "start_date": "2026-01-01", "end_date": "2026-12-31"}, format="json")
        self.assertEqual(response.status_code, 403)
