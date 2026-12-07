from observability.metrics import meter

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
package_creation_count = meter.create_counter("package_creation_count")
purchase_creation_count = meter.create_counter("purchase_creation_count")
