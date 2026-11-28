from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from organization.models import Department, Employee
from tenants.models import Membership, Tenant
from .models import Announcement, Recognition, Survey, SurveyQuestion, SurveyResponse


class EngagementApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.hr = User.objects.create_user(email="engagement.hr@mlvhr.test", password="StrongPass!42", full_name="Engagement HR")
        self.alice = User.objects.create_user(email="alice@mlvhr.test", password="StrongPass!42", full_name="Alice Employee")
        self.bob = User.objects.create_user(email="bob@mlvhr.test", password="StrongPass!42", full_name="Bob Employee")
        self.carol = User.objects.create_user(email="carol@mlvhr.test", password="StrongPass!42", full_name="Carol Employee")
        self.tenant = Tenant.objects.create(name="Engagement Co", slug="engagement-test")
        self.dept = Department.objects.create(tenant=self.tenant, name="People", code="PEO")
        self.other_dept = Department.objects.create(tenant=self.tenant, name="Engineering", code="ENG")
        for user, role in ((self.hr, Membership.Role.HR_ADMIN), (self.alice, Membership.Role.EMPLOYEE), (self.bob, Membership.Role.EMPLOYEE), (self.carol, Membership.Role.EMPLOYEE)):
            Membership.objects.create(tenant=self.tenant, user=user, role=role)
        self.alice_employee = Employee.objects.create(tenant=self.tenant, user=self.alice, employee_number="E-001", legal_name="Alice Employee", preferred_name="Alice", hire_date=date(2020, 11, 30), date_of_birth=date(1995, 12, 1), department=self.dept)
        self.bob_employee = Employee.objects.create(tenant=self.tenant, user=self.bob, employee_number="E-002", legal_name="Bob Employee", hire_date=date(2022, 1, 1), department=self.dept)
        Employee.objects.create(tenant=self.tenant, user=self.carol, employee_number="E-003", legal_name="Carol Employee", hire_date=date(2021, 1, 1), department=self.other_dept)
        self.hr_client = self.client_for(self.hr)
        self.alice_client = self.client_for(self.alice)
        self.bob_client = self.client_for(self.bob)
        self.carol_client = self.client_for(self.carol)

    def client_for(self, user):
        token = APIClient().post("/api/auth/token/", {"email": user.email, "password": "StrongPass!42"}, format="json").data["access"]
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_MLVHR_TENANT=str(self.tenant.id))
        return client

    def make_survey(self, anonymous=True):
        created = self.hr_client.post("/api/engagement/surveys/", {"title": "Team pulse", "anonymous": anonymous}, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        question = self.hr_client.post("/api/engagement/survey-questions/", {
            "survey": created.data["id"], "prompt": "How is your week?", "question_type": "rating", "required": True,
        }, format="json")
        self.assertEqual(question.status_code, 201, question.data)
        opened = self.hr_client.post(f"/api/engagement/surveys/{created.data['id']}/open/", {}, format="json")
        self.assertEqual(opened.status_code, 200, opened.data)
        return created.data["id"], question.data["id"]

    def test_announcement_draft_publish_department_scope_and_employee_cannot_manage(self):
        created = self.hr_client.post("/api/engagement/announcements/", {"title": "People update", "body": "Hello team", "department": str(self.dept.id)}, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(self.alice_client.get("/api/engagement/announcements/").data, [])
        self.assertEqual(self.alice_client.post("/api/engagement/announcements/", {"title": "No", "body": "No"}, format="json").status_code, 403)
        self.hr_client.post(f"/api/engagement/announcements/{created.data['id']}/publish/", {}, format="json")
        self.assertEqual(len(self.alice_client.get("/api/engagement/announcements/").data), 1)
        self.assertEqual(self.carol_client.get("/api/engagement/announcements/").data, [])

    def test_anonymous_survey_submission_is_private_and_one_per_user(self):
        survey_id, question_id = self.make_survey(anonymous=True)
        response = self.alice_client.post(f"/api/engagement/surveys/{survey_id}/respond/", {"answers": {question_id: 4}}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        stored = SurveyResponse.objects.get(survey_id=survey_id)
        self.assertIsNone(stored.respondent)
        self.assertNotIn("respondent", response.data)
        self.assertEqual(len(self.alice_client.get("/api/engagement/survey-responses/").data), 1)
        self.assertEqual(len(self.bob_client.get("/api/engagement/survey-responses/").data), 0)
        duplicate = self.alice_client.post(f"/api/engagement/surveys/{survey_id}/respond/", {"answers": {question_id: 5}}, format="json")
        self.assertEqual(duplicate.status_code, 400)
        invalid = self.bob_client.post(f"/api/engagement/surveys/{survey_id}/respond/", {"answers": {question_id: 8}}, format="json")
        self.assertEqual(invalid.status_code, 400)

    def test_recognition_privacy_self_recognition_and_colleague_minimal_fields(self):
        private = self.alice_client.post("/api/engagement/recognitions/", {"recipient": str(self.bob_employee.id), "badge": "Great teammate", "message": "Thanks for helping", "visibility": "private"}, format="json")
        self.assertEqual(private.status_code, 201, private.data)
        self.assertEqual(self.carol_client.get("/api/engagement/recognitions/").data, [])
        self.assertEqual(len(self.bob_client.get("/api/engagement/recognitions/").data), 1)
        own = self.alice_client.post("/api/engagement/recognitions/", {"recipient": str(self.alice_employee.id), "message": "To myself"}, format="json")
        self.assertEqual(own.status_code, 400)
        colleagues = self.alice_client.get("/api/engagement/colleagues/").data
        self.assertNotIn(str(self.alice_employee.id), [item["id"] for item in colleagues])
        self.assertEqual(set(colleagues[0]), {"id", "name", "department"})

    def test_celebrations_include_upcoming_events_without_birth_date(self):
        with patch("engagement.views.timezone.localdate", return_value=date(2026, 11, 26)):
            response = self.alice_client.get("/api/engagement/celebrations/")
        self.assertEqual(response.status_code, 200)
        birthday = next(item for item in response.data if item["event_type"] == "birthday")
        self.assertEqual(birthday["employee_id"], str(self.alice_employee.id))
        self.assertEqual(birthday["event_date"], "2026-12-01")
        self.assertNotIn("date_of_birth", birthday)

    def test_foreign_department_and_survey_question_are_rejected(self):
        other_tenant = Tenant.objects.create(name="Other Co", slug="engagement-other")
        foreign_department = Department.objects.create(tenant=other_tenant, name="Other", code="OTH")
        announcement = self.hr_client.post("/api/engagement/announcements/", {"title": "Foreign", "body": "No", "department": str(foreign_department.id)}, format="json")
        self.assertEqual(announcement.status_code, 400)
        survey_id, _ = self.make_survey()
        foreign_survey = Survey.objects.create(tenant=other_tenant, title="Foreign", created_by=self.hr)
        question = self.hr_client.post("/api/engagement/survey-questions/", {"survey": str(foreign_survey.id), "prompt": "No"}, format="json")
        self.assertEqual(question.status_code, 400)
        self.assertTrue(Survey.objects.filter(pk=survey_id).exists())

