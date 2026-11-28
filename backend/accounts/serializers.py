from rest_framework import serializers
from .models import User


class CurrentUserSerializer(serializers.ModelSerializer):
    memberships = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "is_staff", "memberships"]

    def get_memberships(self, user):
        return [{"tenant_id": str(m.tenant_id), "tenant_name": m.tenant.name, "role": m.role, "status": m.status}
                for m in user.tenant_memberships.select_related("tenant").filter(status="active")]
