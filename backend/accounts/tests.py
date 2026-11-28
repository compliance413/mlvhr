from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient


class AccountApiTests(TestCase):
    def test_jwt_login_and_me(self):
        user = get_user_model().objects.create_user(email="hr@example.com", password="StrongPass!42", full_name="HR Admin")
        client = APIClient()
        response = client.post("/api/auth/token/", {"email": user.email, "password": "StrongPass!42"}, format="json")
        self.assertEqual(response.status_code, 200)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        me = client.get("/api/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["email"], user.email)
