from django.contrib.auth import get_user_model
from django.db.models import Count
from opentelemetry.metrics import Observation

from users.constants import UserType

User = get_user_model()


def get_total_users(options):
    for item in User.objects.values("user_type").annotate(total=Count("id")):
        user_type = "Unknown"
        if item["user_type"] == UserType.END_USER:
            user_type = UserType.END_USER.name
        elif item["user_type"] == UserType.AGENCY:
            user_type = UserType.AGENCY.name
        elif item["user_type"] == UserType.ADMIN:
            user_type = UserType.ADMIN.name
        yield Observation(item["total"], {"user_type": user_type})
