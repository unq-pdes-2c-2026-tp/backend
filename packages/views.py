import logging
from datetime import date

import requests
from django.contrib.auth import get_user_model
from django.db.models import Sum, Value, Count, Avg
from django.db.models.fields import DecimalField
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework import (
    serializers,
    status,
    mixins,
)
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import (
    ModelViewSet,
    ReadOnlyModelViewSet,
    GenericViewSet,
)

from packages.aggregation import aggregate_package_purchase, aggregate_package_review
from packages.filters import (
    AgencyFilterSet,
    HotelFilterSet,
    PackageFilterSet,
)
from packages.flight_api_client import FlightAPIClient
from packages.models import (
    Agency,
    Hotel,
    Package,
    PackagePurchase,
    City,
    PackageFavorite,
    PackageReview,
)
from packages.observability.definitions import (
    agency_creation_count,
    package_creation_count,
)
from packages.serializers import (
    AgencySerializer,
    HotelSerializer,
    PackageSerializer,
    PackagePurchaseSerializer,
    SpenderSerializer,
    TopCityByPurchasesSerializer,
    TopCityByReviewsSerializer,
    TopAgencyByRevenueSerializer,
    AgencyDetailedSerializer,
    PackageAdminSerializer,
    PackageFavoriteSerializer,
    PackageReviewSerializer,
)
from users.constants import UserType
from users.permissions import (
    AdminPermission,
    AgencyPermission,
    EndUserPermission,
)

User = get_user_model()


logger = logging.getLogger(__name__)


class AgencyViewSet(ModelViewSet):
    queryset = Agency.objects.all()
    serializer_class = AgencySerializer
    filterset_class = AgencyFilterSet

    def perform_create(self, serializer):
        agency_creation_count.add(1)
        return super().perform_create(serializer)

    def get_permissions(self):
        base_permissions = super().get_permissions()

        if self.action in ("create", "update", "partial_update", "destroy"):
            base_permissions.append(AdminPermission())

        return base_permissions

    @action(
        methods=["get"],
        url_path="detailed",
        permission_classes=[IsAuthenticated, AdminPermission],
        detail=False,
    )
    def list_detailed(self, request):
        queryset = self.filter_queryset(self.get_queryset())

        page = self.paginate_queryset(queryset)
        page = page or queryset
        agency_ids = [agency.id for agency in page]

        today = timezone.now()
        first_day_of_month = today.replace(day=1)

        revenue_by_id = (
            PackagePurchase.objects.filter(
                datetime__gte=first_day_of_month,
                datetime__lte=today,
                package__agency_id__in=agency_ids,
            )
            .values("package__agency_id")
            .annotate(
                total_revenue=Coalesce(
                    Sum("price"),
                    Value(0.0),
                    output_field=DecimalField(),
                )
            )
        )

        revenue_by_id = {
            item["package__agency_id"]: item["total_revenue"] for item in revenue_by_id
        }

        score_by_agency = (
            Agency.objects.filter(id__in=agency_ids)
            .values("id")
            .annotate(avg_score=Avg("packages__packagepurchase__packagereview__score"))
        )
        score_by_agency = {item["id"]: item["avg_score"] for item in score_by_agency}
        results = []
        for agency in page:
            results.append(
                {
                    "id": agency.id,
                    "name": agency.name,
                    "total_revenue": revenue_by_id.get(agency.id, 0),
                    "avg_score": score_by_agency.get(agency.id),
                }
            )

        return Response(AgencyDetailedSerializer(results, many=True).data)


class HotelViewSet(ReadOnlyModelViewSet):
    queryset = Hotel.objects.all()
    serializer_class = HotelSerializer
    filterset_class = HotelFilterSet


class PackageViewSet(ModelViewSet):
    queryset = (
        Package.objects.select_related("agency", "hotel")
        .annotate(
            avg_score=Avg("packagepurchase__packagereview__score"),
            reviews_count=Count("packagepurchase__packagereview"),
        )
        .order_by("-id")
        .all()
    )
    serializer_class = PackageSerializer
    filterset_class = PackageFilterSet
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        queryset = super().get_queryset()
        if user.user_type == UserType.AGENCY:
            queryset = queryset.filter(agency_id=user.agency_id)
        return queryset

    def get_permissions(self):
        base_permissions = super().get_permissions()

        if self.action in ("create", "update", "partial_update", "destroy"):
            base_permissions.append((AgencyPermission | AdminPermission)())

        return base_permissions

    def get_serializer_class(self):
        if (
            self.action in ("create", "update", "partial_update")
            and self.request.user.user_type == UserType.ADMIN
        ):
            return PackageAdminSerializer
        return super().get_serializer_class()

    def perform_create(self, serializer):
        if (
            self.request.user.user_type == UserType.AGENCY
            and self.request.user.agency_id is None
        ):
            raise serializers.ValidationError(
                {"agency": "El usuario agencia debe tener una agencia asociada."}
            )
        if self.request.user.user_type == UserType.ADMIN:
            agency = serializer.validated_data.get("agency")
        else:
            agency = self.request.user.agency

        serializer.save(agency=agency)
        package_creation_count.add(1)


class FlightListView(APIView):
    def get(self, request):
        date_from = request.query_params.get("date_from")
        date_to = request.query_params.get("date_to")
        try:
            date_from = date.fromisoformat(date_from) if date_from else None
            date_to = date.fromisoformat(date_to) if date_to else None
        except ValueError:
            return Response(
                {"detail": "Las fechas deben usar el formato YYYY-MM-DD."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            payload = FlightAPIClient().get_flights(
                request.query_params.get("search", "")
            )
        except requests.RequestException as error:
            return Response(
                {
                    "detail": "No se pudo consultar la API de vuelos.",
                    "error": str(error),
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        flights = (
            payload.get("results", payload) if isinstance(payload, dict) else payload
        )

        if date_from or date_to:
            flights = [
                flight
                for flight in flights
                if (not date_from or date.fromisoformat(flight["fecha"]) >= date_from)
                and (not date_to or date.fromisoformat(flight["fecha"]) <= date_to)
            ]
        return Response(flights)


class PackagePurchaseViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    GenericViewSet,
):
    queryset = (
        PackagePurchase.objects.select_related(
            "package", "package__hotel__city", "package__agency", "user"
        )
        .prefetch_related("packagereview_set")
        .annotate(
            package_avg_score=Avg("package__packagepurchase__packagereview__score"),
            package_reviews_count=Count("package__packagepurchase__packagereview"),
        )
        .order_by("-datetime")
        .all()
    )
    serializer_class = PackagePurchaseSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        queryset = super().get_queryset()

        if user.user_type == UserType.END_USER:
            return queryset.filter(user=user)

        if user.user_type == UserType.AGENCY:
            return queryset.filter(package__agency_id=user.agency_id)

        if user.user_type == UserType.ADMIN:
            return queryset

        return queryset.none()

    def get_permissions(self):
        base_permissions = super().get_permissions()

        if self.action == "create":
            base_permissions.append(EndUserPermission())

        return base_permissions

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(
        methods=["get"],
        detail=False,
        url_path="top-spenders",
        permission_classes=[IsAuthenticated, AdminPermission],
    )
    def top_spenders(self, request):
        result = aggregate_package_purchase(
            dimension_field="user",
            dimension_name="user",
            dimension_model=User,
            expression=Coalesce(Sum("price"), Value(0.0), output_field=DecimalField()),
            result_key="total_spent",
        )

        return Response(SpenderSerializer(result, many=True).data)

    @action(
        methods=["get"],
        detail=False,
        url_path="top-cities-by-purchases",
        permission_classes=[IsAuthenticated, AdminPermission],
    )
    def top_cities_by_purchases(self, request):
        result = aggregate_package_purchase(
            dimension_field="package__hotel__city",
            dimension_name="city",
            dimension_model=City,
            expression=Count("id"),
            result_key="total_purchases",
        )

        return Response(TopCityByPurchasesSerializer(result, many=True).data)

    @action(
        methods=["get"],
        detail=False,
        url_path="top-cities-by-reviews",
        permission_classes=[IsAuthenticated, AdminPermission],
    )
    def top_cities_by_reviews(self, request):
        result = aggregate_package_review(
            dimension_field="package_purchase__package__hotel__city",
            dimension_name="city",
            dimension_model=City,
            expression=Avg("score"),
            result_key="avg_reviews",
        )

        return Response(TopCityByReviewsSerializer(result, many=True).data)

    @action(
        methods=["get"],
        detail=False,
        url_path="top-agencies-by-revenue",
        permission_classes=[IsAuthenticated, AdminPermission],
    )
    def top_agencies_by_revenue(self, request):
        result = aggregate_package_purchase(
            dimension_field="package__agency",
            dimension_name="agency",
            dimension_model=Agency,
            expression=Coalesce(Sum("price"), Value(0.0), output_field=DecimalField()),
            result_key="total_revenue",
        )

        return Response(TopAgencyByRevenueSerializer(result, many=True).data)


class PackageFavoriteViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    mixins.ListModelMixin,
    GenericViewSet,
):
    queryset = PackageFavorite.objects.select_related("package", "user").all()
    serializer_class = PackageFavoriteSerializer
    permission_classes = [IsAuthenticated, EndUserPermission]

    def get_queryset(self):
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class PackageReviewViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.ListModelMixin,
    GenericViewSet,
):
    queryset = PackageReview.objects.select_related(
        "package_purchase",
        "package_purchase__package",
        "package_purchase__package__agency",
        "package_purchase__user",
    ).all()
    serializer_class = PackageReviewSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        queryset = super().get_queryset()

        # Filtros opcionales por query params (?package=1 o ?package_purchase=5)
        package_id = self.request.query_params.get("package")
        if package_id:
            queryset = queryset.filter(package_purchase__package_id=package_id)

        purchase_id = self.request.query_params.get("package_purchase")
        if purchase_id:
            queryset = queryset.filter(package_purchase_id=purchase_id)

        if user.user_type == UserType.END_USER:
            return queryset.filter(package_purchase__user=user)

        if user.user_type == UserType.AGENCY:
            return queryset.filter(package_purchase__package__agency_id=user.agency_id)

        if user.user_type == UserType.ADMIN:
            return queryset

        return queryset.none()

    def get_permissions(self):
        base_permissions = super().get_permissions()

        if self.action in ("create", "update", "partial_update"):
            base_permissions.append(EndUserPermission())

        return base_permissions
