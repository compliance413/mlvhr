import calendar
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from django.db import IntegrityError
from django.db.models import Q, Sum

from attendance.models import Holiday
from attendance.models import HolidayCalendar
from organization.models import Employee
from .models import EmployeeLeaveAssignment, LeaveBalanceTransaction, LeaveRequest, LeaveType

CENT = Decimal("0.01")


def balance_for(employee, leave_type):
    return LeaveBalanceTransaction.objects.filter(
        tenant=employee.tenant, employee=employee, leave_type=leave_type,
    ).aggregate(balance=Sum("amount"))["balance"] or Decimal("0.00")


def leave_days(employee, policy, start_date, end_date):
    weekdays = set(policy.working_days or [0, 1, 2, 3, 4])
    calendar_qs = HolidayCalendar.objects.filter(tenant=employee.tenant).filter(
        Q(location__isnull=True) | Q(location=employee.location)
    )
    holidays = set(Holiday.objects.filter(
        tenant=employee.tenant, calendar__in=calendar_qs,
        holiday_date__range=(start_date, end_date), optional=False,
    ).values_list("holiday_date", flat=True))
    days = 0
    current = start_date
    while current <= end_date:
        if current.weekday() in weekdays and current not in holidays:
            days += 1
        current = date.fromordinal(current.toordinal() + 1)
    return Decimal(days)


def current_assignment(employee, start_date, end_date):
    return EmployeeLeaveAssignment.objects.filter(
        tenant=employee.tenant,
        employee=employee,
        effective_from__lte=start_date,
    ).filter(Q(effective_to__isnull=True) | Q(effective_to__gte=end_date)).select_related("policy").first()


def available_entitlement(employee, leave_type, start_date, end_date):
    assignment = current_assignment(employee, start_date, end_date)
    if not assignment or not assignment.policy.active:
        return None, None
    if assignment.policy.effective_from > start_date or (assignment.policy.effective_to and assignment.policy.effective_to < end_date):
        return assignment, None
    entitlement = assignment.policy.entitlements.filter(tenant=employee.tenant, leave_type=leave_type).first()
    return assignment, entitlement


def accrue_leave(as_of, tenant=None):
    created_count = 0
    assignments = EmployeeLeaveAssignment.objects.filter(
        effective_from__lte=as_of,
        policy__active=True,
        employee__status="active",
    ).select_related("tenant", "employee", "policy").prefetch_related("policy__entitlements")
    if tenant is not None:
        assignments = assignments.filter(tenant=tenant)
    for assignment in assignments:
        start = max(assignment.effective_from, assignment.policy.effective_from)
        end = min(as_of, assignment.effective_to or as_of, assignment.policy.effective_to or as_of)
        if end < start:
            continue
        for entitlement in assignment.policy.entitlements.all():
            events = []
            if entitlement.carry_forward_limit >= 0:
                for year in range(start.year, end.year + 1):
                    boundary = date(year, 1, 1)
                    if start < boundary <= end:
                        events.append((boundary, 0, "carry_forward", f"{year - 1}-{year}", Decimal("0.00")))
            if entitlement.accrual_frequency == "monthly" and entitlement.annual_entitlement > 0:
                year, month = start.year, start.month
                while (year, month) <= (end.year, end.month):
                    period_start = date(year, month, 1)
                    period_end = date(year, month, calendar.monthrange(year, month)[1])
                    if start <= period_start and period_end <= end:
                        monthly_amount = (entitlement.annual_entitlement / Decimal(12)).quantize(CENT, rounding=ROUND_HALF_UP)
                        if month == 12 and start <= date(year, 1, 1):
                            monthly_amount = entitlement.annual_entitlement - monthly_amount * Decimal(11)
                        events.append((period_end, 1, "accrual", f"{year:04d}-{month:02d}", monthly_amount))
                    if month == 12:
                        year, month = year + 1, 1
                    else:
                        month += 1
            elif entitlement.accrual_frequency == "annual" and entitlement.annual_entitlement > 0:
                for year in range(start.year, end.year + 1):
                    period_start = date(year, 1, 1)
                    if start <= period_start <= end:
                        events.append((period_start, 1, "accrual", f"{year:04d}", entitlement.annual_entitlement))
            for effective_date, _, event_type, period_key, amount in sorted(events):
                if event_type == "carry_forward":
                    reference = f"carry-forward:{assignment.id}:{period_key}"
                    prior_balance = LeaveBalanceTransaction.objects.filter(
                        tenant=assignment.tenant, employee=assignment.employee,
                        leave_type=entitlement.leave_type, effective_date__lt=effective_date,
                    ).aggregate(balance=Sum("amount"))["balance"] or Decimal("0.00")
                    carried_balance = min(max(prior_balance, Decimal("0.00")), entitlement.carry_forward_limit)
                    _, created = LeaveBalanceTransaction.objects.get_or_create(
                        tenant=assignment.tenant, employee=assignment.employee,
                        leave_type=entitlement.leave_type,
                        transaction_type=LeaveBalanceTransaction.TransactionType.CARRY_FORWARD,
                        source_reference=reference,
                        defaults={
                            "effective_date": effective_date,
                            "amount": carried_balance - prior_balance,
                            "note": f"Year end carry forward capped at {entitlement.carry_forward_limit} days",
                        },
                    )
                else:
                    reference = f"accrual:{assignment.id}:{period_key}"
                    _, created = LeaveBalanceTransaction.objects.get_or_create(
                        tenant=assignment.tenant, employee=assignment.employee,
                        leave_type=entitlement.leave_type,
                        transaction_type=LeaveBalanceTransaction.TransactionType.ACCRUAL,
                        source_reference=reference,
                        defaults={"effective_date": effective_date, "amount": amount, "note": f"{entitlement.get_accrual_frequency_display()} leave accrual"},
                    )
                created_count += int(created)
    return created_count


def post_leave_debit(leave_request, actor):
    reference = f"leave-request:{leave_request.id}"
    try:
        transaction, created = LeaveBalanceTransaction.objects.get_or_create(
            tenant=leave_request.tenant,
            employee=leave_request.employee,
            leave_type=leave_request.leave_type,
            transaction_type=LeaveBalanceTransaction.TransactionType.REQUEST,
            source_reference=reference,
            defaults={
                "amount": -leave_request.requested_days,
                "effective_date": leave_request.start_date,
                "note": f"Approved leave request {leave_request.id}",
                "created_by": actor,
            },
        )
    except IntegrityError:
        return False
    return created
