import logging
from opentelemetry import trace

from django.contrib.auth.models import BaseUserManager

tracer = trace.get_tracer(__name__)

logger = logging.getLogger(__name__)


class UserManager(BaseUserManager):
    def create_user(self, email=None, password=None, **extra_fields):
        logger.info(f"Creating user with email {email}, extra_fields: {extra_fields}")
        if not email:
            raise ValueError("Email required")
        user = self.model(email=self.normalize_email(email), **extra_fields)
        with tracer.start_as_current_span("password save"):
            user.set_password(password)
        with tracer.start_as_current_span("user save"):
            user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return self.create_user(email, password, **extra_fields)
