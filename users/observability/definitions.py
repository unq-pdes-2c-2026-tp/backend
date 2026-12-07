from observability.metrics import meter
from users.observability.retrievers import get_total_users

user_login_count = meter.create_counter("user_login_count")
user_failed_login_count = meter.create_counter("user_failed_login_count")
user_creation_count = meter.create_counter("user_creation_count")
meter.create_observable_gauge(
    "user_count",
    callbacks=[get_total_users],
    description="Cantidad actual de usuarios",
    unit="{user}",
)
