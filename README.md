# MLVHR

MLVHR is a modular, tenant-aware HRMS and talent management platform for Indian organizations.

## Phase 1 foundation status

This first slice establishes Django/DRF, a custom user model, companies (tenants), tenant memberships and role-based access, JWT endpoints, and a minimal React/Tailwind client. Business modules will be added one at a time.

## Windows setup

Requirements: Python 3.11+ and Node.js 20+.

```powershell
cd "D:\Payroll Soft"
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
python backend\manage.py migrate
python backend\manage.py createsuperuser
python backend\manage.py runserver
```

In a second terminal:

```powershell
cd "D:\Payroll Soft\frontend"
npm.cmd install
npm.cmd run dev
```

Before storing real employee data, set both `DJANGO_SECRET_KEY` and `MLVHR_FIELD_ENCRYPTION_KEY` in `backend/.env`. Generate them with:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Keep the field encryption key backed up securely. Employee phone, address, and date of birth are encrypted at rest; losing or changing that key makes existing encrypted values unreadable.

API is at `http://127.0.0.1:8000/api/`; frontend is at `http://localhost:5173/`. SQLite is the development default. Set `DB_ENGINE=postgres` and the `POSTGRES_*` variables in `backend/.env` to use PostgreSQL. Redis/Celery are introduced with the first asynchronous feature module.

## Initial API

- `POST /api/auth/token/` — obtain JWT (`email`, `password`)
- `POST /api/auth/token/refresh/` — refresh JWT
- `GET /api/auth/me/` — current user and tenant memberships
- `GET/POST /api/tenants/` — list or create companies for the signed-in user
- `GET/POST /api/tenants/{id}/members/` — list or add members (tenant admin only for writes)

All tenant data access is membership-scoped. A tenant is selected with `X-MLVHR-Tenant: <tenant UUID>`; the server confirms membership before using it. The tenant header is a selector, not proof of access.

## Tests

```powershell
python backend\manage.py test accounts.tests tenants.tests
```

The existing `integrated_hr.db` is preserved and not used by this new project.

## Employee and Organization module

Select the company on the MLVHR workspace and use the Employees, Departments, Designations, and Locations sections. HR Admin and Payroll Admin can create records. Managers can view their own profile and direct reports; employees can view their own profile. Employee document files are private and require an authorized download endpoint.

All organization routes require both a JWT bearer token and `X-MLVHR-Tenant` with a company UUID:

- `/api/organization/departments/`, `/locations/`, `/designations/`
- `/api/organization/employees/`
- `/api/organization/employees/{employee_id}/history/`
- `/api/organization/employees/{employee_id}/documents/` (multipart upload; PDF, PNG, JPG, JPEG, DOCX up to 10 MB)
- `/api/organization/employees/{employee_id}/documents/{document_id}/download/`

Verify this module with `python backend\manage.py test organization.tests`.

## Attendance module

After signing in, choose **Attendance** in the company workspace. Employees can check in/out and request a correction. Managers can view their own and direct reports' records and decide direct report correction requests. HR Admin and Payroll Admin can configure shifts, assignments, holiday calendars and holidays, and review tenant attendance.

Attendance endpoints require the JWT bearer token and `X-MLVHR-Tenant` company UUID:

- `/api/attendance/shifts/`
- `/api/attendance/shift-assignments/`
- `/api/attendance/records/`, `/records/check-in/`, `/records/check-out/`
- `/api/attendance/regularizations/`, `/regularizations/{request_id}/decide/`
- `/api/attendance/holiday-calendars/`, `/api/attendance/holidays/`

Worked minutes subtract the configured shift break. Overtime is time worked above the scheduled shift duration after its break. Overnight shifts are supported. Verify with `python backend\manage.py test attendance.tests`.

## Leave module

Use the **Leave** workspace to request leave, review balances, configure leave types and policies, set annual entitlements, and assign policies. HR Admin and Payroll Admin can post opening balances or adjustments and run accruals. Managers can review direct reports' requests; employees see their own balances and requests. Leave requests use the assigned policy's weekday schedule and exclude non-optional holidays from company or matching location calendars. Document-required leave types accept an employee-visible file uploaded to the employee profile.

Leave endpoints require the JWT bearer token and `X-MLVHR-Tenant` company UUID:

- `/api/leave/types/`, `/api/leave/policies/`, `/api/leave/entitlements/`, `/api/leave/assignments/`
- `/api/leave/balances/`, `/api/leave/transactions/`, `/api/leave/accrue/`
- `/api/leave/requests/`, `/api/leave/requests/{request_id}/decide/`, `/api/leave/requests/{request_id}/cancel/`

Accrual is idempotent and is not scheduled automatically yet. Run `python backend\manage.py accrue_leave` daily or after policy changes; use `--as-of YYYY-MM-DD` for a specific date and `--tenant-id UUID` to limit it to one company. Monthly policies post a full month's accrual when the employee is assigned from the first of that month; annual policies grant the configured amount on January 1. Year-boundary carry-forward is capped by each entitlement's configured limit. Verify with `python backend\manage.py test leave.tests`.

## Payroll module

In the workspace, select **Payroll**. Payroll Admin and HR Admin can configure salary components and structures, set employee compensation and effective dates, manage statutory rule sets, create monthly payroll periods, calculate and complete runs, review arrears, and verify employee bank accounts. Employees can view and download their own payslips and submit investment declarations; payroll administrators can review those declarations.

Payroll endpoints require a JWT bearer token and the `X-MLVHR-Tenant` company UUID:

- `/api/payroll/components/`, `/structures/`, `/structure-components/`, `/compensations/`
- `/api/payroll/bank-accounts/` (`/{id}/verify/` for HR/Payroll Admin)
- `/api/payroll/statutory-rules/`, `/tax-declarations/` (`/{id}/submit/`, `/{id}/review/`)
- `/api/payroll/periods/`, `/runs/` (`/{id}/calculate/`, `/{id}/complete/`, `/{id}/lines/`, `/{id}/bank-export/`)
- `/api/payroll/adjustments/` (`/{id}/decide/`), `/lines/`, `/payslips/` (`/{id}/download/`), `/bank-exports/` (`/{id}/download/`)

Set up active salary components, a salary structure, its fixed or percentage components, and effective-dated employee compensation before calculating a run. The calculation is saved as line items and a rule snapshot. Approved unpaid leave is prorated using the employee's leave policy working days; approved arrears for the period are included. Complete the calculated run to generate private PDF payslips. A bank CSV is available only after completion and only when every employee on the run has a verified bank account.

Statutory calculations are configuration-driven; MLVHR does not ship prescribed PF, ESI, Professional Tax, TDS, or other legal rates. Add a rule set with an effective date and jurisdiction (usually `IN` or a state name/code). Its JSON configuration supports `basis` (`gross`, `taxable_gross`, `taxable_after_declarations`, or `component_codes`), `employee_rate_percent`, `employer_rate_percent`, `fixed_employee`, `fixed_employer`, `wage_ceiling`, `minimum_wage`, `maximum_wage`, and employee/employer caps. Rates and thresholds must be reviewed and maintained by the company for the applicable jurisdiction and period.

`reportlab` is installed from `backend\requirements.txt` for payslip PDFs. Verify Payroll and the preceding modules with:

```powershell
python backend\manage.py test accounts.tests tenants.tests organization.tests attendance.tests leave.tests payroll.tests
```

## Employee Self-Service

Choose **My MLVHR** in the workspace for shortcuts to attendance, leave, and payroll, a personal overview, employee-visible letters and documents, and profile updates. Employees can submit a change request for preferred name, work email, phone, address, or date of birth. HR Admin and Payroll Admin review each request before MLVHR applies the requested values. Employee number, legal name, manager, organization placement, employment status, and compensation remain HR-managed. Letters are downloaded from the employee-visible documents uploaded to that employee's profile.

Self-service profile endpoints (JWT and `X-MLVHR-Tenant` required):

- `GET/POST /api/organization/profile-change-requests/`
- `POST /api/organization/profile-change-requests/{request_id}/decide/` with `decision: approve|reject` (HR Admin or Payroll Admin only)

Verify the profile request and review flow with `python backend\manage.py test organization.tests`.

## Recruitment (ATS)

Recruiters, HR Admin, and Payroll Admin can manage job requisitions, candidate records, applications, interview schedules, and offers from **Recruitment**. Hiring managers can view requisitions assigned to them, see their assigned interviews, and submit interview feedback. Candidate contact details, resumes, interview notes, and offer files are tenant-scoped; resumes and generated offer letters are stored privately and served through authorized download endpoints.

Recruitment API endpoints require a JWT and `X-MLVHR-Tenant` company UUID:

- `/api/recruitment/requisitions/` (create, update status, close)
- `/api/recruitment/candidates/` and `/candidates/{candidate_id}/resume/` (private PDF/DOC/DOCX upload and download, 10 MB maximum)
- `/api/recruitment/applications/` (pipeline stage updates)
- `/api/recruitment/interviewers/`, `/interviews/`, `/interviews/{interview_id}/feedback/`
- `/api/recruitment/offers/`, `/offers/{offer_id}/issue/`, `/offers/{offer_id}/letter/`, `/offers/{offer_id}/decision/`

Create and open a requisition, add a candidate, then create an application to put the candidate in the pipeline. Schedule an interview with an active company recruiter, manager, or HR Admin. Interviewers submit one rating and recommendation per interview. Create a draft offer to advance the application to **Offer**, issue its PDF letter, and record an acceptance to move the application to **Hired**. Test the module with `python backend\manage.py test recruitment.tests`.

## Onboarding

HR Admin and Payroll Admin can create onboarding templates with dated checklist, document, asset allocation, and induction tasks, then start an onboarding case for an employee. Tasks are assigned to the employee, HR, or manager and can be started and completed from the case view. Employees can upload their onboarding documents; HR reviews and accepts them or requests a correction. Hiring managers can see their direct reports' cases and complete assigned tasks. Uploaded files remain private and are served through authenticated download endpoints.

Onboarding endpoints require JWT authentication and `X-MLVHR-Tenant`:

- `/api/onboarding/templates/`, `/template-tasks/`
- `/api/onboarding/cases/` (create from a template and employee)
- `/api/onboarding/tasks/`, `/tasks/{task_id}/start/`, `/tasks/{task_id}/complete/`
- `/api/onboarding/documents/`, `/documents/{document_id}/download/`, `/documents/{document_id}/review/`

The employee must already exist in the organization directory. Starting a case copies the selected template tasks and calculates their due dates from the case start date. A case is marked complete when all its tasks are complete. Verify with `python backend\manage.py test onboarding.tests`.

## Performance Management

HR Admin and Payroll Admin can create and open review cycles and initialize self and manager reviews for active employees with linked accounts. Employees write their own reflections and update their goals; managers review their direct reports, add a rating, and can request 360 feedback from active company members. HR reviews submitted records and approves manager reviews. Employees see their manager's feedback and rating only after HR approval. Anonymous peer feedback omits the colleague's identity from the response.

Performance endpoints require a JWT and `X-MLVHR-Tenant`:

- `/api/performance/cycles/` (`/{cycle_id}/open/`, `/initialize/`, `/close/`)
- `/api/performance/goals/`
- `/api/performance/reviews/` (`/{review_id}/submit/`, `/{review_id}/approve/`)
- `/api/performance/feedback-requests/` (`/{request_id}/respond/`)
- `/api/performance/members/` (active company member choices for 360 requests)

Initialize reviews after opening the cycle. Employees and managers can edit and submit only reviews assigned to them; managers see direct reports and HR can approve submitted reviews. Goal progress is recorded from 0 to 100. Test with `python backend\manage.py test performance.tests`.

## Learning

HR Admin and Payroll Admin manage the course catalog and assign courses. Managers can assign courses to direct reports. Employees can start assigned courses, record progress from 0 to 99 percent, and mark a course complete. Completing a course that awards a certificate generates a private PDF certificate, available through an authenticated download endpoint.

Learning API endpoints require a JWT and `X-MLVHR-Tenant`:

- `/api/learning/courses/`
- `/api/learning/assignments/` (`/{assignment_id}/start/`, `/progress/`, `/complete/`, `/certificate/`)

Assignments require an active course and active employee in the same company. Employees see only their assignments, managers see direct reports, and HR sees company assignments. Test with `python backend\manage.py test learning.tests`.

## Exit Management

Employees and managers can submit or withdraw their own resignation requests. HR Admin reviews and approves or rejects requests; approval creates default IT, manager, and HR clearance tasks. HR can complete or waive each item. Payroll Admin prepares the full and final settlement with salary due, leave encashment, gratuity, bonus or other earnings, and deductions; MLVHR calculates the net amount and requires a payment date before marking it paid. HR can complete the exit only after all clearance items are completed or waived and settlement is paid. Completion marks the employee record as exited using the approved last working day.

Exit API endpoints require a JWT and `X-MLVHR-Tenant`:

- `/api/exits/cases/` (`/{id}/approve/`, `/reject/`, `/withdraw/`, `/complete/`)
- `/api/exits/clearance/` (`/{id}/complete/`, `/waive/`)
- `/api/exits/settlements/`

HR can see all company cases and clearances; employees see their own requests and managers see direct reports. Payroll and HR roles can review settlement records, while only Payroll Admin can create or pay a settlement. Test with `python backend\manage.py test exit_management.tests`.

## Public Render demo deployment

The Render demo is a separate service backed by a fresh PostgreSQL database. It does not upload or copy the local SQLite database. The container builds the React production bundle, serves it from Django with HTTPS-aware production settings, applies migrations, and seeds only synthetic sample records. The demo account password comes from the private `MLVHR_DEMO_PASSWORD` service variable and must never be committed to GitHub. Keep this instance for demonstration data only; do not enter real employee, payroll, candidate, or document data.

Deploy from the Render Blueprint at `render.yaml` after connecting this repository to GitHub. Render assigns an `onrender.com` URL and provides HTTPS. The free web service may sleep while idle, and its free PostgreSQL database expires after 30 days; upgrade or back up the database before relying on it beyond the demo period.

Local development remains `python backend\\manage.py runserver` plus `npm.cmd run dev` from `frontend`.
