from datetime import date
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient
from organization.models import Employee
from tenants.models import Membership, Tenant
from exit_management.models import ExitCase, ClearanceTask, FinalSettlement

class ExitManagementApiTests(TestCase):
    def setUp(self):
        User=get_user_model()
        self.hr=User.objects.create_user(email='exit.hr@mlvhr.test',password='StrongPass!42',full_name='Exit HR')
        self.payroll=User.objects.create_user(email='exit.payroll@mlvhr.test',password='StrongPass!42',full_name='Exit Payroll')
        self.employee_user=User.objects.create_user(email='exit.employee@mlvhr.test',password='StrongPass!42',full_name='Exit Employee')
        self.other=User.objects.create_user(email='exit.other@mlvhr.test',password='StrongPass!42',full_name='Other Employee')
        self.tenant=Tenant.objects.create(name='Exit Co',slug='exit-test')
        for u,r in [(self.hr,Membership.Role.HR_ADMIN),(self.payroll,Membership.Role.PAYROLL_ADMIN),(self.employee_user,Membership.Role.EMPLOYEE),(self.other,Membership.Role.EMPLOYEE)]: Membership.objects.create(tenant=self.tenant,user=u,role=r)
        self.employee=Employee.objects.create(tenant=self.tenant,user=self.employee_user,employee_number='X-001',legal_name='Exit Employee',hire_date=date(2020,1,1))
        self.other_employee=Employee.objects.create(tenant=self.tenant,user=self.other,employee_number='X-002',legal_name='Other Employee',hire_date=date(2021,1,1))
        self.hr_client=self.client_for(self.hr);self.payroll_client=self.client_for(self.payroll);self.employee_client=self.client_for(self.employee_user);self.other_client=self.client_for(self.other)
    def client_for(self,user):
        token=APIClient().post('/api/auth/token/',{'email':user.email,'password':'StrongPass!42'},format='json').data['access'];c=APIClient();c.credentials(HTTP_AUTHORIZATION=f'Bearer {token}',HTTP_X_MLVHR_TENANT=str(self.tenant.id));return c
    def submit_case(self):
        r=self.employee_client.post('/api/exits/cases/',{'requested_last_day':'2026-12-31','reason':'Career change'},format='json');self.assertEqual(r.status_code,201,r.data);return r.data
    def approve(self,case_id):
        r=self.hr_client.post(f'/api/exits/cases/{case_id}/approve/',{},format='json');self.assertEqual(r.status_code,200,r.data);return r.data
    def test_resignation_approval_clearance_settlement_and_completion(self):
        case=self.submit_case();self.assertEqual(str(case['employee']),str(self.employee.id))
        self.assertEqual(self.other_client.get('/api/exits/cases/').data,[])
        self.approve(case['id'])
        tasks=ClearanceTask.objects.filter(exit_case_id=case['id']);self.assertEqual(tasks.count(),4)
        for task in tasks:self.hr_client.post(f'/api/exits/clearance/{task.id}/complete/',{},format='json')
        settlement=self.payroll_client.post('/api/exits/settlements/',{'exit_case':case['id'],'salary_due':'1000.00','leave_encashment':'500.00','gratuity':'250.00','deductions':'100.00'},format='json')
        self.assertEqual(settlement.status_code,201,settlement.data);self.assertEqual(settlement.data['net_amount'],'1650.00')
        paid=self.payroll_client.patch(f"/api/exits/settlements/{settlement.data['id']}/",{'status':'paid','payment_date':'2026-12-31'},format='json')
        self.assertEqual(paid.status_code,200,paid.data)
        done=self.hr_client.post(f"/api/exits/cases/{case['id']}/complete/",{},format='json')
        self.assertEqual(done.status_code,200,done.data)
        self.employee.refresh_from_db();self.assertEqual(self.employee.status,Employee.Status.EXITED);self.assertEqual(self.employee.exit_date,date(2026,12,31))
    def test_employee_cannot_resign_for_another_employee_or_view_foreign_tenant(self):
        bad=self.employee_client.post('/api/exits/cases/',{'employee':str(self.other_employee.id),'requested_last_day':'2026-12-31','reason':'No'},format='json')
        self.assertEqual(bad.status_code,400)
        self.assertEqual(self.payroll_client.get('/api/exits/clearance/').status_code,200)
        foreign_tenant=Tenant.objects.create(name='Elsewhere',slug='exit-elsewhere')
        foreign=Employee.objects.create(tenant=foreign_tenant,employee_number='F-01',legal_name='Foreign',hire_date=date(2022,1,1))
        case=self.hr_client.post('/api/exits/cases/',{'employee':str(foreign.id),'requested_last_day':'2026-12-31','reason':'No'},format='json')
        self.assertEqual(case.status_code,400,case.data)
    def test_hr_must_complete_clearance_and_payroll_must_supply_nonnegative_settlement(self):
        case=self.submit_case();self.approve(case['id'])
        blocked=self.hr_client.post(f"/api/exits/cases/{case['id']}/complete/",{},format='json');self.assertEqual(blocked.status_code,400)
        negative=self.payroll_client.post('/api/exits/settlements/',{'exit_case':case['id'],'salary_due':'10','deductions':'11'},format='json');self.assertEqual(negative.status_code,400)
        forbidden=self.employee_client.post(f"/api/exits/cases/{case['id']}/approve/",{},format='json');self.assertEqual(forbidden.status_code,403)

