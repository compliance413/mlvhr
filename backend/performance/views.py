from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from organization.models import Employee
from tenants.models import Membership
from .models import FeedbackRequest, Goal, PeerFeedback, PerformanceCycle, PerformanceReview
from .permissions import PerformancePermission, PERFORMANCE_ADMINS
from .serializers import (
    FeedbackRequestSerializer, GoalSerializer, PeerFeedbackSubmissionSerializer,
    PerformanceCycleSerializer, PerformanceReviewSerializer,
)


class PerformanceCycleViewSet(viewsets.ModelViewSet):
    serializer_class = PerformanceCycleSerializer
    permission_classes = [IsAuthenticated, PerformancePermission]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        return PerformanceCycle.objects.filter(tenant=self.request.tenant).annotate(review_count=models_count_reviews())

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant, created_by=self.request.user)

    def create(self, request, *args, **kwargs):
        if request.membership.role not in PERFORMANCE_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can create review cycles.")
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        if request.membership.role not in PERFORMANCE_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can edit review cycles.")
        return super().update(request, *args, **kwargs)

    @action(detail=True, methods=["post"], url_path="open")
    def open_cycle(self, request, pk=None):
        if request.membership.role not in PERFORMANCE_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can open a review cycle.")
        cycle = self.get_object()
        if cycle.status == PerformanceCycle.Status.CLOSED:
            raise ValidationError({"detail": "A closed review cycle cannot be reopened."})
        cycle.status = PerformanceCycle.Status.OPEN
        cycle.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(cycle).data)

    @action(detail=True, methods=["post"], url_path="close")
    def close_cycle(self, request, pk=None):
        if request.membership.role not in PERFORMANCE_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can close a review cycle.")
        cycle = self.get_object()
        cycle.status = PerformanceCycle.Status.CLOSED
        cycle.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(cycle).data)

    @action(detail=True, methods=["post"], url_path="initialize")
    @transaction.atomic
    def initialize(self, request, pk=None):
        if request.membership.role not in PERFORMANCE_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can initialize reviews.")
        cycle = self.get_object()
        if cycle.status != PerformanceCycle.Status.OPEN:
            raise ValidationError({"detail": "Open the cycle before generating reviews."})
        created = 0
        employees = Employee.objects.filter(tenant=request.tenant, status=Employee.Status.ACTIVE, user__tenant_memberships__tenant=request.tenant, user__tenant_memberships__status=Membership.Status.ACTIVE).select_related("user", "manager__user").distinct()
        for employee in employees:
            if not employee.user_id:
                continue
            _, was_created = PerformanceReview.objects.get_or_create(
                tenant=request.tenant, cycle=cycle, employee=employee,
                review_type=PerformanceReview.ReviewType.SELF, defaults={"reviewer": employee.user},
            )
            created += int(was_created)
            if employee.manager and employee.manager.user_id:
                _, was_created = PerformanceReview.objects.get_or_create(
                    tenant=request.tenant, cycle=cycle, employee=employee,
                    review_type=PerformanceReview.ReviewType.MANAGER, defaults={"reviewer": employee.manager.user},
                )
                created += int(was_created)
        return Response({"created": created, "cycle": str(cycle.id)})


def models_count_reviews():
    from django.db.models import Count
    return Count("reviews", distinct=True)


class GoalViewSet(viewsets.ModelViewSet):
    serializer_class = GoalSerializer
    permission_classes = [IsAuthenticated, PerformancePermission]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        qs = Goal.objects.filter(tenant=self.request.tenant).select_related("employee", "cycle", "created_by")
        if self.request.membership.role in PERFORMANCE_ADMINS:
            return qs
        if self.request.membership.role == Membership.Role.EMPLOYEE:
            return qs.filter(employee__user=self.request.user)
        return qs.filter(employee__manager_id=self.request.employee_profile_id)

    def perform_create(self, serializer):
        employee = serializer.validated_data["employee"]
        if self.request.membership.role == Membership.Role.EMPLOYEE and employee.user_id != self.request.user.id:
            raise PermissionDenied("Employees can create goals only for themselves.")
        if self.request.membership.role == Membership.Role.MANAGER and employee.manager_id != self.request.employee_profile_id:
            raise PermissionDenied("Managers can create goals only for direct reports.")
        cycle = serializer.validated_data["cycle"]
        if cycle.status != PerformanceCycle.Status.OPEN:
            raise ValidationError({"cycle": "Goals can be added only to an open cycle."})
        serializer.save(tenant=self.request.tenant, created_by=self.request.user)

    def update(self, request, *args, **kwargs):
        goal = self.get_object()
        if {"employee", "cycle"} & set(request.data.keys()):
            raise ValidationError("Goal owner and review cycle cannot be changed after creation.")
        if request.membership.role not in PERFORMANCE_ADMINS and not (goal.employee.user_id == request.user.id or goal.employee.manager_id == request.employee_profile_id):
            raise PermissionDenied("You cannot update this goal.")
        if goal.cycle.status != PerformanceCycle.Status.OPEN:
            raise ValidationError({"detail": "Goals in a closed cycle cannot be changed."})
        return super().update(request, *args, **kwargs)


class PerformanceReviewViewSet(viewsets.ModelViewSet):
    serializer_class = PerformanceReviewSerializer
    permission_classes = [IsAuthenticated, PerformancePermission]
    http_method_names = ["get", "patch", "post", "head", "options"]

    def get_queryset(self):
        qs = PerformanceReview.objects.filter(tenant=self.request.tenant).select_related("cycle", "employee", "employee__manager", "reviewer", "approved_by")
        if self.request.membership.role in PERFORMANCE_ADMINS:
            return qs
        if self.request.membership.role == Membership.Role.EMPLOYEE:
            return qs.filter(employee__user=self.request.user)
        return qs.filter(employee__manager_id=self.request.employee_profile_id)

    def update(self, request, *args, **kwargs):
        review = self.get_object()
        if review.status != PerformanceReview.Status.DRAFT or review.cycle.status != PerformanceCycle.Status.OPEN:
            raise ValidationError({"detail": "Only draft reviews in an open cycle can be edited."})
        if request.membership.role not in PERFORMANCE_ADMINS:
            if review.reviewer_id != request.user.id:
                raise PermissionDenied("Only the assigned reviewer can edit this review.")
            allowed = {"self_reflection"} if review.review_type == PerformanceReview.ReviewType.SELF else {"manager_feedback", "rating"}
            if set(request.data.keys()) - allowed:
                raise PermissionDenied("Update only the fields for your assigned review role.")
        return super().update(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        raise PermissionDenied("Reviews are generated by HR when a cycle is initialized.")

    @action(detail=True, methods=["post"], url_path="submit")
    def submit(self, request, pk=None):
        review = self.get_object()
        if review.status != PerformanceReview.Status.DRAFT or review.cycle.status != PerformanceCycle.Status.OPEN:
            raise ValidationError({"detail": "Only a draft review in an open cycle can be submitted."})
        if request.membership.role not in PERFORMANCE_ADMINS and review.reviewer_id != request.user.id:
            raise PermissionDenied("Only the assigned reviewer can submit this review.")
        if review.review_type == PerformanceReview.ReviewType.MANAGER and review.rating is None:
            raise ValidationError({"rating": "Add a rating before submitting the manager review."})
        review.status = PerformanceReview.Status.SUBMITTED
        review.submitted_at = timezone.now()
        review.save(update_fields=["status", "submitted_at", "updated_at"])
        return Response(self.get_serializer(review).data)

    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request, pk=None):
        if request.membership.role not in PERFORMANCE_ADMINS:
            raise PermissionDenied("Only HR Admin or Payroll Admin can approve reviews.")
        review = self.get_object()
        if review.status != PerformanceReview.Status.SUBMITTED:
            raise ValidationError({"detail": "Submit the review before approval."})
        review.status = PerformanceReview.Status.APPROVED
        review.approved_by = request.user
        review.approved_at = timezone.now()
        review.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
        return Response(self.get_serializer(review).data)


class FeedbackRequestViewSet(viewsets.ModelViewSet):
    serializer_class = FeedbackRequestSerializer
    permission_classes = [IsAuthenticated, PerformancePermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = FeedbackRequest.objects.filter(tenant=self.request.tenant).select_related("review__employee", "review__cycle", "requested_from", "requested_by").prefetch_related("feedback")
        if self.request.membership.role in PERFORMANCE_ADMINS:
            return qs
        return qs.filter(Q(requested_from=self.request.user) | Q(requested_by=self.request.user)).distinct()

    def create(self, request, *args, **kwargs):
        if request.membership.role not in PERFORMANCE_ADMINS | {Membership.Role.MANAGER}:
            raise PermissionDenied("Only HR Admin or a manager can request peer feedback.")
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        review = serializer.validated_data["review"]
        if review.cycle.status != PerformanceCycle.Status.OPEN:
            raise ValidationError({"review": "Feedback can be requested only during an open cycle."})
        if self.request.membership.role == Membership.Role.MANAGER and review.employee.manager_id != self.request.employee_profile_id:
            raise PermissionDenied("Managers can request feedback only for direct reports.")
        serializer.save(tenant=self.request.tenant, requested_by=self.request.user)

    @action(detail=True, methods=["post"], url_path="respond")
    def respond(self, request, pk=None):
        feedback_request = self.get_object()
        if feedback_request.requested_from_id != request.user.id:
            raise PermissionDenied("This peer feedback request is assigned to another company member.")
        if feedback_request.status != FeedbackRequest.Status.PENDING:
            raise ValidationError({"detail": "This feedback request has already been answered."})
        serializer = PeerFeedbackSubmissionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        PeerFeedback.objects.create(tenant=request.tenant, request=feedback_request, **serializer.validated_data)
        feedback_request.status = FeedbackRequest.Status.COMPLETED
        feedback_request.submitted_at = timezone.now()
        feedback_request.save(update_fields=["status", "submitted_at", "updated_at"])
        feedback_request.refresh_from_db()
        return Response(self.get_serializer(feedback_request).data, status=status.HTTP_201_CREATED)


class PerformanceMembersView(APIView):
    permission_classes = [IsAuthenticated, PerformancePermission]

    def get(self, request):
        memberships = Membership.objects.filter(tenant=request.tenant, status=Membership.Status.ACTIVE).select_related("user").order_by("user__full_name", "user__email")
        return Response([{"id": str(item.user_id), "full_name": item.user.full_name or item.user.email, "email": item.user.email, "role": item.role} for item in memberships])
