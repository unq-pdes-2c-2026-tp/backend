from django.db.models import Count, Avg, Value
from django.db.models.fields import DecimalField
from django.db.models.functions import Coalesce
from opentelemetry.metrics import Observation

from packages.aggregation import aggregate_package_purchase
from packages.models import City, Agency, Package, PackageReview


def purchases_by_city(options):
    for item in aggregate_package_purchase(
        dimension_field="package__hotel__city",
        dimension_name="city",
        dimension_model=City,
        expression=Count("id"),
        result_key="total_purchases",
        limit=50,
    ):
        yield Observation(item["total_purchases"], {"city": item["city"].name})


def get_total_agencies(options):
    yield Observation(Agency.objects.count())


def get_total_packages(options):
    yield Observation(Package.objects.count())


def get_avg_rating(options):
    yield Observation(
        PackageReview.objects.aggregate(
            avg_score=Coalesce(
                Avg("score"),
                Value(0),
                output_field=DecimalField(max_digits=4, decimal_places=2),
            )
        )["avg_score"]
    )
