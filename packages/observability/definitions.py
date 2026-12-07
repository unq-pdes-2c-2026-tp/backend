from observability.metrics import meter
from packages.observability.retrievers import (
    purchases_by_city,
    get_total_agencies,
    get_total_packages,
    get_avg_rating,
)

flights_api_request_duration = meter.create_histogram(
    "flights_api_request_duration",
    unit="s",
    description="Duracion de requests a la API de vuelos",
)

flights_api_errors = meter.create_counter(
    "flights_api_errors",
    description="Conteo de errores de la api de vuelos",
)
agency_creation_count = meter.create_counter("agency_creation_count")

meter.create_observable_gauge(
    "agency_count",
    callbacks=[get_total_agencies],
    description="Cantidad actual de agencias",
    unit="{agency}",
)


package_creation_count = meter.create_counter("package_creation_count")
meter.create_observable_gauge(
    "package_count",
    callbacks=[get_total_packages],
    description="Cantidad actual de paquetes",
    unit="{package}",
)

purchase_creation_count = meter.create_counter("purchase_creation_count")

meter.create_observable_gauge(
    "purchase_creation_total",
    callbacks=[purchases_by_city],
    description="Cantidad actual de compras por ciudad",
    unit="{purchase}",
)

meter.create_observable_gauge(
    "avg_score",
    callbacks=[get_avg_rating],
    description="Promedio de ratings",
    unit="{%}",
)
