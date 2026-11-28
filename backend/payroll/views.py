from django.core.files.storage import default_storage
from django.db import transaction
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from organization.models import Employee
from .models import (
    BankTransferExport, EmployeeBankAccount, EmployeeCompensation, EmployeeTaxDeclaration,
    PayrollAdjustment, PayrollLine, PayrollPeriod, PayrollRun, Payslip, SalaryComponent,
    SalaryStructure, SalaryStructureComponent, StatutoryRuleSet,
)
from .permissions import PAYROLL_ROLES, PayrollAdminPermission, PayrollEmployeeAccessPermission
from .serializers import (
    BankAccountSerializer, BankTransferExportSerializer, EmployeeCompensationSerializer,
    EmployeeTaxDeclarationSerializer, PayrollAdjustmentSerializer, PayrollLineSerializer,
    PayrollPeriodSerializer, PayrollRunSerializer, PayslipSerializer, SalaryComponentSerializer,
    SalaryStructureComponentSerializer, SalaryStructureSerializer, StatutoryRuleSetSerializer,
)
from .services import calculate_payroll_run, complete_payroll_run, generate_bank_export


class PayrollAdminViewSet(viewsets.ModelViewSet):
    permission_classes = [PayrollAdminPermission]
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant)


class SalaryComponentViewSet(PayrollAdminViewSet):
    serializer_class = SalaryComponentSerializer

    def get_queryset(self):
        return SalaryComponent.objects.filter(tenant=self.request.tenant)


class SalaryStructureViewSet(PayrollAdminViewSet):
    serializer_class = SalaryStructureSerializer

    def get_queryset(self):
        return SalaryStructure.objects.filter(tenant=self.request.tenant).prefetch_related("components")


class SalaryStructureComponentViewSet(PayrollAdminViewSet):
    serializer_class = SalaryStructureComponentSerializer

    def get_queryset(self):
        return SalaryStructureComponent.objects.filter(tenant=self.request.tenant).select_related("structure", "component", "based_on")


class EmployeeCompensationViewSet(PayrollAdminViewSet):
    serializer_class = EmployeeCompensationSerializer

    def get_queryset(self):
        return EmployeeCompensation.objects.filter(tenant=self.request.tenant).select_related("employee", "structure")


class StatutoryRuleSetViewSet(PayrollAdminViewSet):
    serializer_class = StatutoryRuleSetSerializer

    def get_queryset(self):
        return StatutoryRuleSet.objects.filter(tenant=self.request.tenant)


class PayrollPeriodViewSet(PayrollAdminViewSet):
    serializer_class = PayrollPeriodSerializer
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        return PayrollPeriod.objects.filter(tenant=self.request.tenant)

    def perform_update(self, serializer):
        if serializer.instance.status == PayrollPeriod.Status.COMPLETED:
            raise ValidationError({"detail": "A completed payroll period cannot be changed."})
        serializer.save()


class PayrollRunViewSet(PayrollAdminViewSet):
    serializer_class = PayrollRunSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return PayrollRun.objects.filter(tenant=self.request.tenant).select_related("period").prefetch_related("lines")

    def perform_create(self, serializer):
        period = serializer.validated_data["period"]
        if period.status == PayrollPeriod.Status.COMPLETED:
            raise ValidationError({"period": "A completed period cannot have another payroll run."})
        run_number = (period.runs.order_by("-run_number").values_list("run_number", flat=True).first() or 0) + 1
        serializer.save(tenant=self.request.tenant, run_number=run_number, started_by=self.request.user)

    @action(detail=True, methods=["post"], url_path="calculate")
    @transaction.atomic
    def calculate(self, request, pk=None):
        run = self.get_object()
        calculate_payroll_run(run, request.user)
        run.refresh_from_db()
        return Response(self.get_serializer(run).data)

    @action(detail=True, methods=["post"], url_path="complete")
    @transaction.atomic
    def complete(self, request, pk=None):
        run = self.get_object()
        complete_payroll_run(run)
        run.refresh_from_db()
        return Response(self.get_serializer(run).data)

    @action(detail=True, methods=["get"], url_path="lines")
    def lines(self, request, pk=None):
        run = self.get_object()
        return Response(PayrollLineSerializer(run.lines.select_related("employee").prefetch_related("items"), many=True).data)

    @action(detail=True, methods=["post"], url_path="bank-export")
    def bank_export(self, request, pk=None):
        run = self.get_object()
        export = generate_bank_export(run, request.user)
        return Response(BankTransferExportSerializer(export).data, status=status.HTTP_201_CREATED)


class PayrollAdjustmentViewSet(PayrollAdminViewSet):
    serializer_class = PayrollAdjustmentSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return PayrollAdjustment.objects.filter(tenant=self.request.tenant).select_related("period", "employee", "approved_by", "applied_run")

    @action(detail=True, methods=["post"], url_path="decide")
    def decide(self, request, pk=None):
        adjustment = self.get_object()
        if adjustment.status != PayrollAdjustment.Status.PENDING:
            raise ValidationError({"detail": "This adjustment has already been reviewed."})
        decision = request.data.get("decision")
        if decision not in {"approve", "reject"}:
            raise ValidationError({"decision": "Choose approve or reject."})
        adjustment.status = PayrollAdjustment.Status.APPROVED if decision == "approve" else PayrollAdjustment.Status.REJECTED
        adjustment.approved_by = request.user if decision == "approve" else None
        adjustment.save(update_fields=["status", "approved_by", "updated_at"])
        return Response(self.get_serializer(adjustment).data)


class EmployeeBankAccountViewSet(PayrollAdminViewSet):
    serializer_class = BankAccountSerializer
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        return EmployeeBankAccount.objects.filter(tenant=self.request.tenant).select_related("employee")

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    @action(detail=True, methods=["post"], url_path="verify")
    def verify(self, request, pk=None):
        account = self.get_object()
        account.status = EmployeeBankAccount.Status.VERIFIED
        account.updated_by = request.user
        account.save(update_fields=["status", "updated_by", "updated_at"])
        return Response(self.get_serializer(account).data)


class EmployeeTaxDeclarationViewSet(viewsets.ModelViewSet):
    serializer_class = EmployeeTaxDeclarationSerializer
    permission_classes = [PayrollEmployeeAccessPermission]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        qs = EmployeeTaxDeclaration.objects.filter(tenant=self.request.tenant).select_related("employee", "reviewed_by")
        if self.request.membership.role not in PAYROLL_ROLES:
            return qs.filter(employee_id=self.request.employee_profile_id)
        return qs

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant, employee_id=self.request.employee_profile_id)

    @action(detail=True, methods=["post"], url_path="submit")
    def submit(self, request, pk=None):
        declaration = self.get_object()
        if declaration.status != EmployeeTaxDeclaration.Status.DRAFT:
            raise ValidationError({"detail": "Only draft declarations can be submitted."})
        declaration.status = EmployeeTaxDeclaration.Status.SUBMITTED
        declaration.submitted_at = timezone.now()
        declaration.save(update_fields=["status", "submitted_at", "updated_at"])
        return Response(self.get_serializer(declaration).data)

    @action(detail=True, methods=["post"], url_path="review", permission_classes=[PayrollAdminPermission])
    def review(self, request, pk=None):
        declaration = self.get_object()
        if declaration.status != EmployeeTaxDeclaration.Status.SUBMITTED:
            raise ValidationError({"detail": "Only submitted declarations can be reviewed."})
        decision = request.data.get("decision")
        if decision not in {"approve", "reject"}:
            raise ValidationError({"decision": "Choose approve or reject."})
        declaration.status = EmployeeTaxDeclaration.Status.APPROVED if decision == "approve" else EmployeeTaxDeclaration.Status.REJECTED
        declaration.reviewed_by = request.user
        declaration.reviewed_at = timezone.now()
        declaration.save(update_fields=["status", "reviewed_by", "reviewed_at", "updated_at"])
        return Response(self.get_serializer(declaration).data)


class PayslipViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PayslipSerializer
    permission_classes = [PayrollEmployeeAccessPermission]

    def get_queryset(self):
        qs = Payslip.objects.filter(tenant=self.request.tenant, payroll_line__run__status=PayrollRun.Status.COMPLETED).select_related("payroll_line__employee", "payroll_line__run__period")
        if self.request.membership.role not in PAYROLL_ROLES:
            return qs.filter(payroll_line__employee_id=self.request.employee_profile_id)
        return qs

    @action(detail=True, methods=["get"], url_path="download")
    def download(self, request, pk=None):
        payslip = self.get_object()
        file_obj = default_storage.open(payslip.storage_key, "rb")
        filename = f"MLVHR-{payslip.payroll_line.employee.employee_number}-{payslip.payroll_line.run.period.start_date:%Y-%m}.pdf"
        return FileResponse(file_obj, as_attachment=True, filename=filename, content_type="application/pdf")


class BankTransferExportViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = BankTransferExportSerializer
    permission_classes = [PayrollAdminPermission]

    def get_queryset(self):
        return BankTransferExport.objects.filter(tenant=self.request.tenant).select_related("run__period")

    @action(detail=True, methods=["get"], url_path="download")
    def download(self, request, pk=None):
        export = self.get_object()
        file_obj = default_storage.open(export.storage_key, "rb")
        return FileResponse(file_obj, as_attachment=True, filename=f"MLVHR-bank-transfer-{export.run.period.start_date:%Y-%m}.csv", content_type="text/csv; charset=utf-8")


class PayrollLinesViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PayrollLineSerializer
    permission_classes = [PayrollEmployeeAccessPermission]

    def get_queryset(self):
        qs = PayrollLine.objects.filter(tenant=self.request.tenant).select_related("employee", "run").prefetch_related("items")
        if self.request.membership.role not in PAYROLL_ROLES:
            return qs.filter(employee_id=self.request.employee_profile_id)
        return qs
