from datetime import date, timedelta
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from tenants.models import Membership, Tenant
from organization.models import Employee
from attendance.models import AttendanceRecord
from payroll.models import PayrollLine
from recruitment.models import Application, JobRequisition

ADMINS = {Membership.Role.HR_ADMIN, Membership.Role.PAYROLL_ADMIN}
ALLOWED = ADMINS | {Membership.Role.RECRUITER, Membership.Role.MANAGER}

class AnalyticsPermission(IsAuthenticated):
    def has_permission(self, request, view):
        if not super().has_permission(request, view): return False
        membership = Membership.objects.select_related("tenant").filter(tenant_id=request.headers.get("X-MLVHR-Tenant"), user=request.user, status=Membership.Status.ACTIVE, tenant__status=Tenant.Status.ACTIVE).first()
        if not membership or membership.role not in ALLOWED: return False
        request.tenant, request.membership = membership.tenant, membership
        request.employee_profile_id = Employee.objects.filter(tenant=membership.tenant, user=request.user).values_list("id", flat=True).first()
        return True

class AnalyticsBase(APIView):
    permission_classes = [AnalyticsPermission]
    def date_range(self, request):
        end = parse_date(request.query_params.get("end_date", "")) if request.query_params.get("end_date") else timezone.localdate()
        start = parse_date(request.query_params.get("start_date", "")) if request.query_params.get("start_date") else end - timedelta(days=364)
        if not start or not end or start > end:
            raise ValidationError({"date_range": "Provide valid start_date and end_date with start_date on or before end_date (YYYY-MM-DD)."})
        if (end - start).days > 3660:
            raise ValidationError({"date_range": "Reports are limited to a 10-year date range."})
        return start, end
    def employees(self, request):
        qs = Employee.objects.filter(tenant=request.tenant)
        if request.membership.role == Membership.Role.MANAGER:
            qs = qs.filter(manager_id=request.employee_profile_id)
        return qs
    def require_admin(self, request):
        if request.membership.role not in ADMINS: raise PermissionDenied("Payroll and workforce cost reports require HR Admin or Payroll Admin access.")
    def dashboard(self, request):
        start, end = self.date_range(request)
        role = request.membership.role
        if role == Membership.Role.RECRUITER:
            return {"period":{"start_date":start,"end_date":end},"hiring_funnel":self.hiring(request,start,end)}
        base = self.employees(request)
        active = base.filter(status=Employee.Status.ACTIVE)
        hires = base.filter(hire_date__range=(start,end)).count()
        exits = base.filter(status=Employee.Status.EXITED, exit_date__range=(start,end)).count()
        grouped = list(active.values("department__name").annotate(count=Count("id")).order_by("department__name"))
        start_headcount = base.filter(hire_date__lt=start).filter(Q(exit_date__isnull=True) | Q(exit_date__gte=start)).count()
        end_headcount = base.filter(hire_date__lte=end).filter(Q(exit_date__isnull=True) | Q(exit_date__gt=end)).count()
        average_headcount = (start_headcount + end_headcount) / 2
        attrition_rate = round(exits / average_headcount * 100, 2) if average_headcount else 0
        result = {"period":{"start_date":start,"end_date":end},"headcount":{"active":active.count(),"on_leave":base.filter(status=Employee.Status.ON_LEAVE).count(),"exited":base.filter(status=Employee.Status.EXITED).count(),"hires_in_period":hires,"exits_in_period":exits,"average_headcount":average_headcount,"attrition_rate_percent":attrition_rate},"department_headcount":[{"department":r["department__name"] or "Unassigned","count":r["count"]} for r in grouped],"attendance_trend":self.attendance(request,start,end)}
        if role in ADMINS:
            result["payroll_cost_trend"] = self.payroll_cost(request,start,end)
            result["hiring_funnel"] = self.hiring(request,start,end)
        return result
    def attendance(self, request,start,end):
        qs=AttendanceRecord.objects.filter(tenant=request.tenant,work_date__range=(start,end))
        if request.membership.role==Membership.Role.MANAGER: qs=qs.filter(employee__manager_id=request.employee_profile_id)
        return [{"month":r["month"].strftime("%Y-%m"),"records":r["records"],"worked_minutes":r["worked"] or 0,"overtime_minutes":r["overtime"] or 0} for r in qs.annotate(month=TruncMonth("work_date")).values("month").annotate(records=Count("id"),worked=Sum("worked_minutes"),overtime=Sum("overtime_minutes")).order_by("month")]
    def payroll_cost(self, request,start,end):
        qs=PayrollLine.objects.filter(tenant=request.tenant,run__status="completed",run__period__payment_date__range=(start,end))
        return [{"month":r["month"].strftime("%Y-%m"),"employees":r["employees"],"gross_pay":r["gross"] or 0,"deductions":r["deductions"] or 0,"employer_contributions":r["employer"] or 0,"net_pay":r["net"] or 0} for r in qs.annotate(month=TruncMonth("run__period__payment_date")).values("month").annotate(employees=Count("employee",distinct=True),gross=Sum("gross_pay"),deductions=Sum("total_deductions"),employer=Sum("employer_contributions"),net=Sum("net_pay")).order_by("month")]
    def hiring(self, request,start,end):
        qs=Application.objects.filter(tenant=request.tenant,applied_at__date__range=(start,end))
        counts={r["stage"]:r["count"] for r in qs.values("stage").annotate(count=Count("id"))}
        return {"applications_by_stage":[{"stage":stage,"count":counts.get(stage,0)} for stage,_ in Application.Stage.choices],"open_requisitions":JobRequisition.objects.filter(tenant=request.tenant,status=JobRequisition.Status.OPEN).count(),"applications":sum(counts.values())}

class AnalyticsDashboardView(AnalyticsBase):
    def get(self,request): return Response(self.dashboard(request))

class AnalyticsExportView(AnalyticsBase):
    def get(self,request):
        start,end=self.date_range(request); report=request.query_params.get("report","headcount")
        if request.membership.role==Membership.Role.RECRUITER and report!="hiring": raise PermissionDenied("Recruiters can export hiring funnel data only.")
        if report in {"payroll","headcount","attendance","exits","hires"} and request.membership.role==Membership.Role.RECRUITER: raise PermissionDenied()
        if report=="payroll":
            self.require_admin(request)
            qs=PayrollLine.objects.filter(tenant=request.tenant,run__status="completed",run__period__payment_date__range=(start,end)).select_related("employee","run__period")
            headers=["payment_date","period","employee_number","employee_name","gross_pay","deductions","employer_contributions","net_pay"]
            rows=((line.run.period.payment_date,line.run.period.name,line.employee.employee_number,line.employee.legal_name,line.gross_pay,line.total_deductions,line.employer_contributions,line.net_pay) for line in qs.order_by("run__period__payment_date","employee__employee_number"))
        elif report in {"hires","exits"}:
            field="hire_date" if report=="hires" else "exit_date"
            qs=self.employees(request).filter(**{f"{field}__range":(start,end)}).select_related("department")
            if report=="exits": qs=qs.filter(status=Employee.Status.EXITED)
            headers=["employee_number","employee_name","department","date"]
            rows=((e.employee_number,e.legal_name,e.department.name if e.department else "",getattr(e,field)) for e in qs.order_by(field,"employee_number"))
        elif report=="attendance":
            qs=AttendanceRecord.objects.filter(tenant=request.tenant,work_date__range=(start,end))
            if request.membership.role==Membership.Role.MANAGER: qs=qs.filter(employee__manager_id=request.employee_profile_id)
            qs=qs.select_related("employee");headers=["work_date","employee_number","employee_name","status","worked_minutes","overtime_minutes"]
            rows=((r.work_date,r.employee.employee_number,r.employee.legal_name,r.status,r.worked_minutes,r.overtime_minutes) for r in qs.order_by("work_date","employee__employee_number"))
        elif report=="hiring":
            qs=Application.objects.filter(tenant=request.tenant,applied_at__date__range=(start,end)).select_related("candidate","requisition")
            headers=["applied_at","candidate_name","requisition_code","requisition_title","stage","source"]
            rows=((a.applied_at,a.candidate.full_name,a.requisition.code,a.requisition.title,a.stage,a.source) for a in qs.order_by("applied_at"))
        elif report=="headcount":
            qs=self.employees(request).filter(status=Employee.Status.ACTIVE).select_related("department")
            headers=["employee_number","employee_name","department","designation","hire_date","status"]
            rows=((e.employee_number,e.legal_name,e.department.name if e.department else "",e.designation.title if e.designation else "",e.hire_date,e.status) for e in qs.order_by("employee_number"))
        else: raise ValidationError({"report":"Choose headcount, hires, exits, attendance, payroll, or hiring."})
        import csv
        response=HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"]=f'attachment; filename="MLVHR-{report}-{start}-{end}.csv"'
        writer=csv.writer(response);writer.writerow(headers)
        for row in rows:
            writer.writerow([("'" + value if isinstance(value, str) and value[:1] in {"=", "+", "-", "@", "\t", "\r"} else value) for value in row])
        return response
