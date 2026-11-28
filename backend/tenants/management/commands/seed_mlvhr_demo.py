import os
from datetime import date, datetime, timedelta
from decimal import Decimal
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.contrib.auth import get_user_model
from tenants.models import Tenant, Membership
from organization.models import Department, Designation, Employee
from attendance.models import AttendanceRecord
from leave.models import LeaveType, LeavePolicy, LeavePolicyEntitlement, EmployeeLeaveAssignment, LeaveBalanceTransaction
from payroll.models import PayrollPeriod, PayrollRun, PayrollLine
from recruitment.models import JobRequisition, Candidate, Application
from onboarding.models import OnboardingTemplate, OnboardingTemplateTask, OnboardingCase, OnboardingTask
from performance.models import PerformanceCycle, Goal
from learning.models import Course, LearningAssignment
from engagement.models import Announcement, Survey, SurveyQuestion, Recognition
from exit_management.models import ExitCase

class Command(BaseCommand):
    help = "Create synthetic MLVHR demo data (requires MLVHR_DEMO_MODE=true)."

    def handle(self, *args, **options):
        if os.getenv("MLVHR_DEMO_MODE") != "true":
            raise CommandError("Set MLVHR_DEMO_MODE=true before creating demo records.")
        password = os.getenv("MLVHR_DEMO_PASSWORD")
        if not password or len(password) < 16:
            raise CommandError("Set MLVHR_DEMO_PASSWORD to a unique password of at least 16 characters.")
        User = get_user_model()
        user, created = User.objects.get_or_create(email="demo.hr@mlvhr.local", defaults={"full_name": "MLVHR Demo HR", "is_active": True})
        if created or not user.check_password(password):
            user.set_password(password)
            user.save(update_fields=["password"])
        tenant, _ = Tenant.objects.get_or_create(slug="mlvhr-demo", defaults={"name": "MLVHR Demo Company", "legal_name": "MLVHR Demo Company", "country": "IN", "timezone": "Asia/Kolkata", "currency": "INR"})
        Membership.objects.get_or_create(tenant=tenant, user=user, defaults={"role": Membership.Role.HR_ADMIN, "status": Membership.Status.ACTIVE})
        people, _ = Department.objects.get_or_create(tenant=tenant, code="PEO", defaults={"name": "People & Culture"})
        ops, _ = Department.objects.get_or_create(tenant=tenant, code="OPS", defaults={"name": "Operations"})
        hr_title, _ = Designation.objects.get_or_create(tenant=tenant, code="HR-01", defaults={"title": "People Operations Lead", "level": "L4"})
        ops_title, _ = Designation.objects.get_or_create(tenant=tenant, code="OPS-01", defaults={"title": "Operations Analyst", "level": "L2"})
        today = timezone.localdate()
        hr, _ = Employee.objects.get_or_create(tenant=tenant, employee_number="DEMO-001", defaults={"user": user, "legal_name": "Demo HR User", "preferred_name": "Demo HR", "work_email": user.email, "department": people, "designation": hr_title, "hire_date": date(2022, 4, 1)})
        if hr.user_id != user.id:
            hr.user = user
            hr.save(update_fields=["user", "updated_at"])
        manager, _ = Employee.objects.get_or_create(tenant=tenant, employee_number="DEMO-002", defaults={"legal_name": "Aarav Mehta", "preferred_name": "Aarav", "work_email": "aarav.mehta@example.test", "department": ops, "designation": ops_title, "manager": hr, "hire_date": date(2023, 2, 1)})
        employee, _ = Employee.objects.get_or_create(tenant=tenant, employee_number="DEMO-003", defaults={"legal_name": "Mira Shah", "preferred_name": "Mira", "work_email": "mira.shah@example.test", "department": ops, "designation": ops_title, "manager": manager, "hire_date": today - timedelta(days=240)})
        for offset in (1, 2):
            workday = today - timedelta(days=offset)
            check_in = timezone.make_aware(datetime.combine(workday, datetime.min.time()).replace(hour=9, minute=15))
            check_out = timezone.make_aware(datetime.combine(workday, datetime.min.time()).replace(hour=18))
            AttendanceRecord.objects.get_or_create(tenant=tenant, employee=employee, work_date=workday, defaults={"check_in_at": check_in, "check_out_at": check_out, "status": AttendanceRecord.Status.COMPLETE, "worked_minutes": 495, "overtime_minutes": 15})
        leave_type, _ = LeaveType.objects.get_or_create(tenant=tenant, code="CL", defaults={"name": "Casual Leave", "paid": True, "active": True})
        policy, _ = LeavePolicy.objects.get_or_create(tenant=tenant, name="Standard India Leave", defaults={"effective_from": date(today.year, 1, 1), "working_days": [0, 1, 2, 3, 4], "active": True})
        LeavePolicyEntitlement.objects.get_or_create(tenant=tenant, policy=policy, leave_type=leave_type, defaults={"annual_entitlement": Decimal("12.00"), "accrual_frequency": "annual", "carry_forward_limit": Decimal("0.00")})
        EmployeeLeaveAssignment.objects.get_or_create(tenant=tenant, employee=employee, policy=policy, effective_from=date(today.year, 1, 1))
        LeaveBalanceTransaction.objects.get_or_create(tenant=tenant, employee=employee, leave_type=leave_type, transaction_type="opening", source_reference="demo-opening", defaults={"amount": Decimal("8.00"), "effective_date": date(today.year, 1, 1), "note": "Synthetic demo opening balance", "created_by": user})
        period_start = today.replace(day=1)
        period_end = (today.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        period, _ = PayrollPeriod.objects.get_or_create(tenant=tenant, start_date=period_start, end_date=period_end, defaults={"name": "Demo " + today.strftime("%B %Y"), "payment_date": period_end, "status": PayrollPeriod.Status.COMPLETED})
        run, _ = PayrollRun.objects.get_or_create(tenant=tenant, period=period, run_number=1, defaults={"status": PayrollRun.Status.COMPLETED, "started_by": user, "completed_at": timezone.now()})
        PayrollLine.objects.get_or_create(tenant=tenant, run=run, employee=employee, defaults={"gross_pay": Decimal("65000.00"), "total_deductions": Decimal("6500.00"), "employer_contributions": Decimal("5000.00"), "net_pay": Decimal("58500.00"), "calculation_snapshot": {"demo": True}})
        req, _ = JobRequisition.objects.get_or_create(tenant=tenant, code="DEMO-REQ-01", defaults={"title": "People Operations Associate", "department": people, "hiring_manager": hr, "owner": user, "openings": 1, "description": "Synthetic role for MLVHR demo.", "requirements": "Demo data only.", "status": JobRequisition.Status.OPEN, "opened_at": timezone.now()})
        candidate, _ = Candidate.objects.get_or_create(tenant=tenant, email="candidate@example.test", defaults={"first_name": "Neha", "last_name": "Rao", "current_title": "HR Coordinator", "current_company": "Example Co", "source": "Referral", "created_by": user})
        Application.objects.get_or_create(tenant=tenant, requisition=req, candidate=candidate, defaults={"stage": Application.Stage.INTERVIEW, "source": "Referral", "created_by": user})
        template, _ = OnboardingTemplate.objects.get_or_create(tenant=tenant, name="Standard Employee Onboarding", defaults={"description": "Synthetic demonstration checklist."})
        template_task, _ = OnboardingTemplateTask.objects.get_or_create(tenant=tenant, template=template, title="Complete profile and policies", defaults={"task_type": "checklist", "assigned_role": "employee", "due_offset_days": 7, "sort_order": 1})
        case, _ = OnboardingCase.objects.get_or_create(tenant=tenant, employee=employee, defaults={"template": template, "start_date": employee.hire_date, "created_by": user})
        OnboardingTask.objects.get_or_create(tenant=tenant, onboarding_case=case, title=template_task.title, defaults={"template_task": template_task, "task_type": template_task.task_type, "assigned_role": template_task.assigned_role, "assigned_to": employee.user, "due_date": today + timedelta(days=7), "sort_order": 1})
        cycle, _ = PerformanceCycle.objects.get_or_create(tenant=tenant, name="Demo Annual Review", defaults={"start_date": date(today.year, 1, 1), "end_date": date(today.year, 12, 31), "status": PerformanceCycle.Status.OPEN, "created_by": user})
        Goal.objects.get_or_create(tenant=tenant, cycle=cycle, employee=employee, title="Improve customer response time", defaults={"description": "Synthetic sample performance goal.", "success_measure": "Reduce median response time", "target_value": "15% reduction", "progress": 65, "weight": 100, "due_date": date(today.year, 12, 31), "status": Goal.Status.ACTIVE, "created_by": user})
        course, _ = Course.objects.get_or_create(tenant=tenant, code="DEMO-SEC-101", defaults={"title": "Security awareness essentials", "category": "Compliance", "provider": "MLVHR Demo", "duration_hours": Decimal("1.0"), "delivery_mode": Course.DeliveryMode.SELF_PACED, "certificate_awarded": True, "active": True, "created_by": user})
        LearningAssignment.objects.get_or_create(tenant=tenant, course=course, employee=employee, defaults={"assigned_by": user, "due_date": today + timedelta(days=30), "progress": 35, "status": LearningAssignment.Status.IN_PROGRESS})
        Announcement.objects.get_or_create(tenant=tenant, title="Welcome to the MLVHR demo workspace", defaults={"body": "This company and its records are synthetic test data. Explore the MLVHR modules safely.", "status": Announcement.Status.PUBLISHED, "pinned": True, "author": user})
        survey, _ = Survey.objects.get_or_create(tenant=tenant, title="Demo team pulse", defaults={"description": "Synthetic survey for feature testing.", "anonymous": True, "status": Survey.Status.ACTIVE, "created_by": user})
        SurveyQuestion.objects.get_or_create(tenant=tenant, survey=survey, prompt="How is your week going?", defaults={"question_type": "rating", "required": True, "sort_order": 1})
        Recognition.objects.get_or_create(tenant=tenant, recipient=employee, sent_by=user, message="Thank you for helping with the demo setup.", defaults={"badge": "Teamwork", "visibility": Recognition.Visibility.COMPANY})
        if not ExitCase.objects.filter(tenant=tenant, employee=manager, status=ExitCase.Status.SUBMITTED).exists():
            ExitCase.objects.create(tenant=tenant, employee=manager, reason="Synthetic pending resignation for workflow preview.", requested_last_day=today + timedelta(days=45), status=ExitCase.Status.SUBMITTED)
        self.stdout.write(self.style.SUCCESS("Synthetic MLVHR demo data is ready."))
