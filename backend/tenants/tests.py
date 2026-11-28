from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from .models import Membership, Tenant


class TenantApiTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(email="owner@example.com", password="StrongPass!42")
        self.client = APIClient()
        token = self.client.post("/api/auth/token/", {"email": self.user.email, "password": "StrongPass!42"}, format="json").data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    def test_create_tenant_creates_owner_membership(self):
        response = self.client.post("/api/tenants/", {"name": "Acme India", "slug": "acme-india"}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertTrue(Membership.objects.filter(user=self.user, tenant__slug="acme-india", role="hr_admin").exists())

    def test_tenant_header_rejects_non_member(self):
        other = Tenant.objects.create(name="Private Co", slug="private-co")
        response = self.client.get("/api/tenants/", HTTP_X_MLVHR_TENANT=str(other.id))
        self.assertEqual(response.status_code, 403)

    def test_list_only_returns_member_tenants(self):
        mine = Tenant.objects.create(name="Mine", slug="mine")
        Tenant.objects.create(name="Other", slug="other")
        Membership.objects.create(tenant=mine, user=self.user, role=Membership.Role.EMPLOYEE)
        response = self.client.get("/api/tenants/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["slug"] for row in response.data], ["mine"])
