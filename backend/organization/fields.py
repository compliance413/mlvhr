from datetime import date

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models
from django.utils.dateparse import parse_date


class _EncryptedFieldMixin:
    @staticmethod
    def _cipher():
        key = getattr(settings, "FIELD_ENCRYPTION_KEY", "")
        try:
            return Fernet(key.encode("ascii") if isinstance(key, str) else key)
        except (ValueError, TypeError, UnicodeEncodeError) as exc:
            raise ImproperlyConfigured("MLVHR_FIELD_ENCRYPTION_KEY must be a valid Fernet key.") from exc

    @classmethod
    def _decrypt(cls, value):
        if value is None or value == "":
            return value
        try:
            return cls._cipher().decrypt(str(value).encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeEncodeError) as exc:
            raise ImproperlyConfigured(
                "Encrypted employee data could not be decrypted. Check that MLVHR_FIELD_ENCRYPTION_KEY matches the key used to encrypt it."
            ) from exc


class EncryptedTextField(_EncryptedFieldMixin, models.TextField):
    description = "Text encrypted at rest using Fernet"

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if value is None or value == "":
            return value
        return self._cipher().encrypt(str(value).encode("utf-8")).decode("ascii")

    def from_db_value(self, value, expression, connection):
        return self._decrypt(value)


class EncryptedDateField(_EncryptedFieldMixin, models.TextField):
    description = "Date encrypted at rest using Fernet"

    def to_python(self, value):
        if value is None or value == "":
            return None
        if isinstance(value, date):
            return value
        parsed = parse_date(str(value))
        if parsed is None:
            raise ValueError("Enter a valid date in YYYY-MM-DD format.")
        return parsed

    def get_prep_value(self, value):
        parsed = self.to_python(value)
        if parsed is None:
            return None
        return self._cipher().encrypt(parsed.isoformat().encode("ascii")).decode("ascii")

    def from_db_value(self, value, expression, connection):
        clear_text = self._decrypt(value)
        return self.to_python(clear_text) if clear_text else None
