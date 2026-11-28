from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from organization.models import Department, Employee
from tenants.models import Membership, Tenant
from attendance.models import AttendanceRecord
from payroll.models import PayrollLine, PayrollPeriod, PayrollRun
from recruitment.models import Application, Candidate, JobRequisition

class AnalyticsApiTests(TestCase):
    def setUp(self):
        User=get_user_model()
        self.hr=User.objects.create_user(email='analytics.hr@mlvhr.test',password='StrongPass!42',full_name='Analytics HR')
        self.manager=User.objects.create_user(email='analytics.manager@mlvhr.test',password='StrongPass!42',full_name='Analytics Manager')
        self.employee_user=User.objects.create_user(email='analytics.employee@mlvhr.test',password='StrongPass!42',full_name='Analytics Employee')
        self.recruiter=User.objects.create_user(email='analytics.recruiter@mlvhr.test',password='StrongPass!42',full_name='Analytics Recruiter')
        self.tenant=Tenant.objects.create(name='Analytics Co',slug='analytics-test')
        for u,r in [(self.hr,Membership.Role.HR_ADMIN),(self.manager,Membership.Role.MANAGER),(self.employee_user,Membership.Role.EMPLOYEE),(self.recruiter,Membership.Role.RECRUITER)]:Membership.objects.create(tenant=self.tenant,user=u,role=r)
        self.dept=Department.objects.create(tenant=self.tenant,name='People',code='PEO')
        today=timezone.localdate()
        self.manager_employee=Employee.objects.create(tenant=self.tenant,user=self.manager,employee_number='A-001',legal_name='Analytics Manager',department=self.dept,hire_date=today-timedelta(days=700))
        self.employee=Employee.objects.create(tenant=self.tenant,user=self.employee_user,employee_number='A-002',legal_name='Analytics Employee',department=self.dept,manager=self.manager_employee,hire_date=today-timedelta(days=100))
        self.exited=Employee.objects.create(tenant=self.tenant,employee_number='A-003',legal_name='Exited Person',department=self.dept,hire_date=today-timedelta(days=600),exit_date=today-timedelta(days=30),status=Employee.Status.EXITED)
        self.hr_client=self.client_for(self.hr);self.manager_client=self.client_for(self.manager);self.employee_client=self.client_for(self.employee_user);self.recruiter_client=self.client_for(self.recruiter)
    def client_for(self,user):
        token=APIClient().post('/api/auth/token/',{'email':user.email,'password':'StrongPass!42'},format='json').data['access'];c=APIClient();c.credentials(HTTP_AUTHORIZATION=f'Bearer {token}',HTTP_X_MLVHR_TENANT=str(self.tenant.id));return c
    def test_dashboard_metrics_and_manager_scope(self):
        today=timezone.localdate();start=today-timedelta(days=60)
        AttendanceRecord.objects.create(tenant=self.tenant,employee=self.employee,work_date=today-timedelta(days=2),worked_minutes=450,overtime_minutes=30,status='complete')
        AttendanceRecord.objects.create(tenant=self.tenant,employee=self.manager_employee,work_date=today-timedelta(days=1),worked_minutes=480,status='complete')
        params={'start_date':start.isoformat(),'end_date':today.isoformat()}
        hr=self.hr_client.get('/api/analytics/dashboard/',params).data
        self.assertEqual(hr['headcount']['active'],2);self.assertEqual(hr['headcount']['exits_in_period'],1)
        self.assertEqual(hr['attendance_trend'][0]['records'],2)
        manager=self.manager_client.get('/api/analytics/dashboard/',params).data
        self.assertEqual(manager['headcount']['active'],1);self.assertEqual(manager['attendance_trend'][0]['records'],1)
        self.assertNotIn('payroll_cost_trend',manager)
        self.assertEqual(self.employee_client.get('/api/analytics/dashboard/').status_code,403)
    def test_payroll_cost_counts_only_completed_runs(self):
        today=timezone.localdate();period=PayrollPeriod.objects.create(tenant=self.tenant,name='Current',start_date=today.replace(day=1),end_date=today,payment_date=today,status='completed')
        run=PayrollRun.objects.create(tenant=self.tenant,period=period,status='completed')
        PayrollLine.objects.create(tenant=self.tenant,run=run,employee=self.employee,gross_pay=Decimal('1000'),total_deductions=Decimal('100'),employer_contributions=Decimal('50'),net_pay=Decimal('900'))
        draft_period=PayrollPeriod.objects.create(tenant=self.tenant,name='Draft',start_date=today-timedelta(days=40),end_date=today-timedelta(days=20),payment_date=today-timedelta(days=20))
        draft=PayrollRun.objects.create(tenant=self.tenant,period=draft_period,status='draft')
        PayrollLine.objects.create(tenant=self.tenant,run=draft,employee=self.manager_employee,gross_pay=Decimal('5000'),net_pay=Decimal('5000'))
        data=self.hr_client.get('/api/analytics/dashboard/',{'start_date':(today-timedelta(days=90)).isoformat(),'end_date':today.isoformat()}).data['payroll_cost_trend']
        self.assertEqual(len(data),1);self.assertEqual(str(data[0]['gross_pay']),'1000')
        csv_response=self.hr_client.get('/api/analytics/export/',{'report':'payroll','start_date':today.isoformat(),'end_date':today.isoformat()})
        self.assertEqual(csv_response.status_code,200);self.assertIn(b'Analytics Employee',csv_response.content)
    def test_recruiter_sees_and_exports_hiring_metrics_only(self):
        today=timezone.localdate();req=JobRequisition.objects.create(tenant=self.tenant,code='REQ-1',title='Engineer',owner=self.recruiter,status='open')
        candidate=Candidate.objects.create(tenant=self.tenant,first_name='Casey',last_name='Candidate',email='casey@mlvhr.test',created_by=self.recruiter)
        Application.objects.create(tenant=self.tenant,requisition=req,candidate=candidate,created_by=self.recruiter,stage=Application.Stage.INTERVIEW)
        data=self.recruiter_client.get('/api/analytics/dashboard/',{'start_date':(today-timedelta(days=2)).isoformat(),'end_date':(today+timedelta(days=1)).isoformat()}).data
        self.assertNotIn('headcount',data);self.assertEqual(data['hiring_funnel']['applications'],1)
        exported=self.recruiter_client.get('/api/analytics/export/',{'report':'hiring','start_date':(today-timedelta(days=2)).isoformat(),'end_date':(today+timedelta(days=1)).isoformat()})
        self.assertEqual(exported.status_code,200);self.assertIn(b'Casey Candidate',exported.content)
        self.assertEqual(self.recruiter_client.get('/api/analytics/export/',{'report':'payroll'}).status_code,403)
    def test_date_validation_and_tenant_header_are_enforced(self):
        invalid=self.hr_client.get('/api/analytics/dashboard/',{'start_date':'2026-12-01','end_date':'2026-11-01'})
        self.assertEqual(invalid.status_code,400)
        client=APIClient();token=APIClient().post('/api/auth/token/',{'email':self.hr.email,'password':'StrongPass!42'},format='json').data['access'];client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(client.get('/api/analytics/dashboard/').status_code,403)
