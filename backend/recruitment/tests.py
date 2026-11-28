from datetime import date
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from organization.models import Employee
from tenants.models import Membership, Tenant
from .models import Candidate


class RecruitmentApiTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.recruiter = User.objects.create_user(email="recruiter@mlvhr.test", password="StrongPass!42", full_name="Ria Recruiter")
        self.tenant = Tenant.objects.create(name="Recruit Co", slug="recruit-test")
        Membership.objects.create(tenant=self.tenant, user=self.recruiter, role=Membership.Role.RECRUITER)
        self.client = self.client_for(self.recruiter)
        self.manager = User.objects.create_user(email="hiring.manager@mlvhr.test", password="StrongPass!42", full_name="Hari Manager")
        Membership.objects.create(tenant=self.tenant, user=self.manager, role=Membership.Role.MANAGER)
        Employee.objects.create(tenant=self.tenant, user=self.manager, employee_number="HM-1", legal_name="Hari Manager", hire_date=date(2020, 1, 1))

    def client_for(self, user):
        token = APIClient().post("/api/auth/token/", {"email": user.email, "password": "StrongPass!42"}, format="json").data["access"]
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_MLVHR_TENANT=str(self.tenant.id))
        return client

    def requisition(self):
        response = self.client.post("/api/recruitment/requisitions/", {
            "code": "eng-01", "title": "Software Engineer", "status": "open", "openings": 2,
            "salary_min": "900000", "salary_max": "1800000", "description": "Build MLVHR.",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def candidate(self):
        response = self.client.post("/api/recruitment/candidates/", {
            "first_name": "Asha", "last_name": "Rao", "email": "asha@example.test", "phone": "+91-9876543210",
            "current_title": "Developer", "source": "Referral",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def application(self):
        req = self.requisition(); candidate = self.candidate()
        response = self.client.post("/api/recruitment/applications/", {"requisition": req["id"], "candidate": candidate["id"], "source": "Referral"}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def test_requisition_and_application_pipeline(self):
        application = self.application()
        self.assertEqual(application["requisition_code"], "ENG-01")
        self.assertEqual(application["candidate_name"], "Asha Rao")
        changed = self.client.patch(f"/api/recruitment/applications/{application['id']}/", {"stage": "screening"}, format="json")
        self.assertEqual(changed.status_code, 200, changed.data)
        self.assertEqual(changed.data["stage"], "screening")
        duplicate = self.client.post("/api/recruitment/applications/", {"requisition": application["requisition"], "candidate": application["candidate"]}, format="json")
        self.assertEqual(duplicate.status_code, 400)

    def test_requisition_validates_salary_range(self):
        response = self.client.post("/api/recruitment/requisitions/", {"code": "BAD-1", "title": "Invalid", "salary_min": 200, "salary_max": 100}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("salary_max", response.data)

    def test_resume_upload_is_private_and_downloadable(self):
        candidate = self.candidate()
        upload = SimpleUploadedFile("asha.pdf", b"%PDF-1.4 private resume", content_type="application/pdf")
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            uploaded = self.client.post(f"/api/recruitment/candidates/{candidate['id']}/resume/", {"file": upload}, format="multipart")
            self.assertEqual(uploaded.status_code, 200, uploaded.data)
            self.assertNotIn(media_root, uploaded.data["resume_name"])
            downloaded = self.client.get(f"/api/recruitment/candidates/{candidate['id']}/resume/")
            self.assertEqual(downloaded.status_code, 200)
            self.assertEqual(b"".join(downloaded.streaming_content), b"%PDF-1.4 private resume")
        invalid = SimpleUploadedFile("asha.exe", b"no", content_type="application/octet-stream")
        rejected = self.client.post(f"/api/recruitment/candidates/{candidate['id']}/resume/", {"file": invalid}, format="multipart")
        self.assertEqual(rejected.status_code, 400)

    def test_interview_feedback_is_limited_to_assigned_interviewer(self):
        application = self.application()
        interview = self.client.post("/api/recruitment/interviews/", {
            "application": application["id"], "interviewer": str(self.recruiter.id),
            "starts_at": "2026-12-01T10:00:00+05:30", "ends_at": "2026-12-01T10:45:00+05:30", "mode": "video",
        }, format="json")
        self.assertEqual(interview.status_code, 201, interview.data)
        manager_client = self.client_for(self.manager)
        self.assertEqual(manager_client.get("/api/recruitment/interviews/").data, [])
        feedback = self.client.post(f"/api/recruitment/interviews/{interview.data['id']}/feedback/", {"rating": 5, "recommendation": "strong_yes", "notes": "Excellent communication"}, format="json")
        self.assertEqual(feedback.status_code, 201, feedback.data)
        self.assertEqual(feedback.data["rating"], 5)
        self.assertEqual(self.client.get(f"/api/recruitment/interviews/{interview.data['id']}/feedback/").data[0]["recommendation"], "strong_yes")

    def test_offer_letter_generation_and_acceptance_moves_candidate_to_hired(self):
        application = self.application()
        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            offer = self.client.post("/api/recruitment/offers/", {
                "application": application["id"], "annual_ctc": "1200000", "currency": "INR", "joining_date": "2027-01-15", "expires_on": "2027-01-05",
            }, format="json")
            self.assertEqual(offer.status_code, 201, offer.data)
            issued = self.client.post(f"/api/recruitment/offers/{offer.data['id']}/issue/", {}, format="json")
            self.assertEqual(issued.status_code, 200, issued.data)
            letter = self.client.get(f"/api/recruitment/offers/{offer.data['id']}/letter/")
            self.assertEqual(letter.status_code, 200)
            self.assertTrue(b"".join(letter.streaming_content).startswith(b"%PDF"))
            decided = self.client.post(f"/api/recruitment/offers/{offer.data['id']}/decision/", {"decision": "accept"}, format="json")
            self.assertEqual(decided.status_code, 200, decided.data)
            self.assertEqual(decided.data["status"], "accepted")
            self.assertEqual(self.client.get(f"/api/recruitment/applications/{application['id']}/").data["stage"], "hired")

    def test_employee_role_cannot_access_candidate_records(self):
        employee = get_user_model().objects.create_user(email="employee@mlvhr.test", password="StrongPass!42")
        Membership.objects.create(tenant=self.tenant, user=employee, role=Membership.Role.EMPLOYEE)
        response = self.client_for(employee).get("/api/recruitment/candidates/")
        self.assertEqual(response.status_code, 403)

    def test_manager_can_review_only_assigned_interviews(self):
        application = self.application()
        interview = self.client.post("/api/recruitment/interviews/", {
            "application": application["id"], "interviewer": str(self.manager.id),
            "starts_at": "2026-12-01T10:00:00+05:30", "ends_at": "2026-12-01T10:45:00+05:30", "mode": "onsite",
        }, format="json")
        self.assertEqual(interview.status_code, 201, interview.data)
        manager_client = self.client_for(self.manager)
        listed = manager_client.get("/api/recruitment/interviews/")
        self.assertEqual([row["id"] for row in listed.data], [interview.data["id"]])
        feedback = manager_client.post(f"/api/recruitment/interviews/{interview.data['id']}/feedback/", {"rating": 4, "recommendation": "yes", "notes": "Good fit"}, format="json")
        self.assertEqual(feedback.status_code, 201, feedback.data)

    def test_interviewer_choices_are_scoped_to_active_company_members(self):
        response = self.client.get("/api/recruitment/interviewers/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual({item["id"] for item in response.data}, {str(self.manager.id), str(self.recruiter.id)})

    def test_tenant_isolation_rejects_foreign_candidate(self):
        other = Tenant.objects.create(name="Other Recruit Co", slug="other-recruit-test")
        foreign = Candidate.objects.create(tenant=other, first_name="Foreign", email="foreign@example.test", created_by=self.recruiter)
        req = self.requisition()
        response = self.client.post("/api/recruitment/applications/", {"requisition": req["id"], "candidate": str(foreign.id)}, format="json")
        self.assertEqual(response.status_code, 400)
