from django.contrib.auth import get_user_model
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .models import Membership, Tenant
from .permissions import IsTenantAdmin, IsTenantMember
from .serializers import MembershipSerializer, TenantSerializer


class TenantViewSet(viewsets.ModelViewSet):
    serializer_class = TenantSerializer
    permission_classes = [IsAuthenticated, IsTenantMember]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return Tenant.objects.filter(memberships__user=self.request.user, memberships__status=Membership.Status.ACTIVE).distinct()

    @action(detail=True, methods=["get", "post"], url_path="members", permission_classes=[IsAuthenticated, IsTenantAdmin])
    def members(self, request, pk=None):
        tenant = self.get_object()
        if request.method == "GET":
            return Response(MembershipSerializer(tenant.memberships.select_related("user"), many=True).data)
        email = request.data.get("email", "").strip().lower()
        role = request.data.get("role", Membership.Role.EMPLOYEE)
        if role not in Membership.Role.values:
            raise ValidationError({"role": "Choose a supported tenant role."})
        User = get_user_model()
        user = User.objects.filter(email=email).first()
        if user is None:
            raise ValidationError({"email": "No MLVHR user exists with this email yet."})
        membership, created = Membership.objects.get_or_create(tenant=tenant, user=user, defaults={"role": role})
        if not created:
            raise ValidationError({"email": "This user is already a member of the company."})
        return Response(MembershipSerializer(membership).data, status=201)
