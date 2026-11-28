import uuid

from django.conf import settings
from django.db import models
from .fields import EncryptedDateField, EncryptedTextField


class TenantRecord(models.Model):
    """Common tenant and timestamp fields for company-owned records."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey("tenants.Tenant", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Department(TenantRecord):
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=30)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="org_department_tenant_code_uniq")]

    def __str__(self):
        return self.name


class Location(TenantRecord):
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=30)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)
    timezone = models.CharField(max_length=64, default="Asia/Kolkata")

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="org_location_tenant_code_uniq")]

    def __str__(self):
        return self.name


class Designation(TenantRecord):
    title = models.CharField(max_length=120)
    code = models.CharField(max_length=30)
    level = models.CharField(max_length=50, blank=True)

    class Meta:
        ordering = ["title"]
        constraints = [models.UniqueConstraint(fields=["tenant", "code"], name="org_designation_tenant_code_uniq")]

    def __str__(self):
        return self.title


class Employee(TenantRecord):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        ON_LEAVE = "on_leave", "On leave"
        EXITED = "exited", "Exited"

    class EmploymentType(models.TextChoices):
        FULL_TIME = "full_time", "Full time"
        PART_TIME = "part_time", "Part time"
        CONTRACT = "contract", "Contract"
        INTERN = "intern", "Intern"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="employee_profiles")
    employee_number = models.CharField(max_length=40)
    legal_name = models.CharField(max_length=200)
    preferred_name = models.CharField(max_length=120, blank=True)
    work_email = models.EmailField(blank=True)
    phone = EncryptedTextField(blank=True, default="")
    date_of_birth = EncryptedDateField(null=True, blank=True)
    address = EncryptedTextField(blank=True, default="")
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.PROTECT, related_name="employees")
    designation = models.ForeignKey(Designation, null=True, blank=True, on_delete=models.PROTECT, related_name="employees")
    location = models.ForeignKey(Location, null=True, blank=True, on_delete=models.PROTECT, related_name="employees")
    manager = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="direct_reports")
    employment_type = models.CharField(max_length=16, choices=EmploymentType.choices, default=EmploymentType.FULL_TIME)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    hire_date = models.DateField()
    exit_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["legal_name", "employee_number"]
        constraints = [
            models.UniqueConstraint(fields=["tenant", "employee_number"], name="org_employee_tenant_number_uniq"),
            models.UniqueConstraint(fields=["tenant", "user"], condition=models.Q(user__isnull=False), name="org_employee_tenant_user_uniq"),
        ]
        indexes = [models.Index(fields=["tenant", "status"]), models.Index(fields=["tenant", "department"])]

    def __str__(self):
        return f"{self.employee_number} · {self.legal_name}"


class EmploymentHistory(TenantRecord):
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="employment_history")
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    department_name = models.CharField(max_length=120, blank=True)
    designation_title = models.CharField(max_length=120, blank=True)
    manager_name = models.CharField(max_length=200, blank=True)
    employment_type = models.CharField(max_length=16, choices=Employee.EmploymentType.choices)
    reason = models.CharField(max_length=240, blank=True)

    class Meta:
        ordering = ["-effective_from", "-created_at"]


class EmployeeProfileChangeRequest(TenantRecord):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="profile_change_requests")
    requested_changes = models.JSONField()
    reason = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="reviewed_profile_changes")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at"]


class EmployeeDocument(TenantRecord):
    class Visibility(models.TextChoices):
        HR_ONLY = "hr_only", "HR only"
        EMPLOYEE = "employee", "Employee can view"

    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="documents")
    document_type = models.CharField(max_length=60)
    display_name = models.CharField(max_length=160)
    storage_key = models.CharField(max_length=500, editable=False)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="uploaded_employee_documents")
    visibility = models.CharField(max_length=16, choices=Visibility.choices, default=Visibility.HR_ONLY)
    expires_at = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
