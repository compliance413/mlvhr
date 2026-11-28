from django.utils.text import slugify
from rest_framework import serializers
from .models import Membership, Tenant


class TenantSerializer(serializers.ModelSerializer):
    slug = serializers.SlugField(required=False, allow_blank=True)

    class Meta:
        model = Tenant
        fields = ["id", "name", "legal_name", "slug", "country", "timezone", "currency", "status", "created_at"]
        read_only_fields = ["id", "status", "created_at"]

    def validate_slug(self, value):
        if Tenant.objects.exclude(pk=getattr(self.instance, "pk", None)).filter(slug=value).exists():
            raise serializers.ValidationError("This company URL identifier is already in use.")
        return value

    def create(self, validated_data):
        if not validated_data.get("slug"):
            validated_data["slug"] = slugify(validated_data["name"])
        tenant = super().create(validated_data)
        Membership.objects.create(tenant=tenant, user=self.context["request"].user, role=Membership.Role.HR_ADMIN)
        return tenant


class MembershipSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    full_name = serializers.CharField(source="user.full_name", read_only=True)

    class Meta:
        model = Membership
        fields = ["id", "email", "full_name", "role", "status", "joined_at"]
        read_only_fields = ["id", "status", "joined_at"]

    def validate_role(self, value):
        if value not in Membership.Role.values:
            raise serializers.ValidationError("Choose a supported tenant role.")
        return value
