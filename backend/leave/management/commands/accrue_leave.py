from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from tenants.models import Tenant
from leave.services import accrue_leave


class Command(BaseCommand):
    help = "Post idempotent monthly/annual leave accrual and year-boundary carry-forward transactions."

    def add_arguments(self, parser):
        parser.add_argument("--as-of", help="Accrue through this date (YYYY-MM-DD); defaults to today.")
        parser.add_argument("--tenant-id", help="Limit accrual to one tenant UUID.")

    def handle(self, *args, **options):
        raw_date = options.get("as_of")
        try:
            as_of = date.fromisoformat(raw_date) if raw_date else timezone.localdate()
        except ValueError as exc:
            raise CommandError("--as-of must use YYYY-MM-DD format.") from exc
        tenant = None
        if options.get("tenant_id"):
            try:
                tenant = Tenant.objects.get(pk=options["tenant_id"])
            except Tenant.DoesNotExist as exc:
                raise CommandError("No tenant exists with that UUID.") from exc
        created = accrue_leave(as_of=as_of, tenant=tenant)
        self.stdout.write(self.style.SUCCESS(f"Created {created} leave accrual transaction(s) through {as_of}."))
