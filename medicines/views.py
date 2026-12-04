import logging

from django.db import transaction
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from kits.models import Kit
from operations.services import log_operation

from .models import Medicine, Package
from .serializers import (
    MedicineSerializer,
    PackageSerializer,
    UsageRequestSerializer,
    UsageResponseSerializer,
)
from .services import InsufficientStock, StockChanged, register_usage, usable_packages

logger = logging.getLogger(__name__)

KIT_ID = OpenApiParameter("kit_pk", int, OpenApiParameter.PATH)
MEDICINE_ID = OpenApiParameter("medicine_pk", int, OpenApiParameter.PATH)
SEARCH = OpenApiParameter("search", str, description="Частина назви препарату")


@extend_schema_view(
    list=extend_schema(parameters=[KIT_ID, SEARCH]),
    create=extend_schema(parameters=[KIT_ID]),
    retrieve=extend_schema(parameters=[KIT_ID]),
    update=extend_schema(parameters=[KIT_ID]),
    partial_update=extend_schema(parameters=[KIT_ID]),
    destroy=extend_schema(parameters=[KIT_ID]),
)
class MedicineViewSet(viewsets.ModelViewSet):
    serializer_class = MedicineSerializer
    permission_classes = [IsAuthenticated]

    def get_kit(self):
        user = self.request.user
        kits = Kit.objects.filter(Q(owner=user) | Q(members=user)).distinct()
        return get_object_or_404(kits, pk=self.kwargs["kit_pk"])

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Medicine.objects.none()
        medicines = Medicine.objects.filter(kit=self.get_kit())
        search = self.request.query_params.get("search", "").strip()
        if search:
            medicines = medicines.filter(search_name__contains=search.lower())
        return medicines

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if not getattr(self, "swagger_fake_view", False):
            context["kit"] = self.get_kit()
        return context

    def perform_create(self, serializer):
        with transaction.atomic():
            medicine = serializer.save(kit=self.get_kit())
            log_operation(medicine.kit, self.request.user, "add", medicine=medicine)
        logger.info("Medicine created: medicine_id=%s user_id=%s", medicine.pk, self.request.user.pk)

    def perform_update(self, serializer):
        with transaction.atomic():
            medicine = serializer.save()
            log_operation(medicine.kit, self.request.user, "edit", medicine=medicine)
        logger.info("Medicine updated: medicine_id=%s user_id=%s", medicine.pk, self.request.user.pk)

    def perform_destroy(self, instance):
        if instance.kit.owner_id != self.request.user.id:
            raise PermissionDenied("Видаляти препарати може лише власник аптечки.")
        medicine_id = instance.pk
        with transaction.atomic():
            removed = sum(package.quantity for package in instance.packages.all())
            log_operation(instance.kit, self.request.user, "delete", medicine=instance, delta=-removed)
            instance.delete()
        logger.info("Medicine deleted: medicine_id=%s user_id=%s", medicine_id, self.request.user.pk)


@extend_schema_view(
    list=extend_schema(parameters=[KIT_ID, MEDICINE_ID]),
    create=extend_schema(parameters=[KIT_ID, MEDICINE_ID]),
    retrieve=extend_schema(parameters=[KIT_ID, MEDICINE_ID]),
    update=extend_schema(parameters=[KIT_ID, MEDICINE_ID]),
    partial_update=extend_schema(parameters=[KIT_ID, MEDICINE_ID]),
    destroy=extend_schema(parameters=[KIT_ID, MEDICINE_ID]),
)
class PackageViewSet(viewsets.ModelViewSet):
    serializer_class = PackageSerializer
    permission_classes = [IsAuthenticated]

    def get_medicine(self):
        user = self.request.user
        kits = Kit.objects.filter(Q(owner=user) | Q(members=user)).distinct()
        kit = get_object_or_404(kits, pk=self.kwargs["kit_pk"])
        return get_object_or_404(Medicine.objects.select_related("kit"), kit=kit, pk=self.kwargs["medicine_pk"])

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Package.objects.none()
        return Package.objects.filter(medicine=self.get_medicine()).order_by("expires_on", "id")

    def perform_create(self, serializer):
        medicine = self.get_medicine()
        with transaction.atomic():
            package = serializer.save(medicine=medicine)
            log_operation(medicine.kit, self.request.user, "add", package=package, delta=package.quantity)
        logger.info("Package created: package_id=%s user_id=%s", package.pk, self.request.user.pk)

    def perform_update(self, serializer):
        old_quantity = serializer.instance.quantity
        with transaction.atomic():
            package = serializer.save()
            log_operation(
                package.medicine.kit, self.request.user, "edit",
                package=package, delta=package.quantity - old_quantity,
            )
        logger.info("Package updated: package_id=%s user_id=%s", package.pk, self.request.user.pk)

    def perform_destroy(self, instance):
        medicine = instance.medicine
        if medicine.kit.owner_id != self.request.user.id:
            raise PermissionDenied("Видаляти упаковки може лише власник аптечки.")
        package_id = instance.pk
        with transaction.atomic():
            log_operation(
                medicine.kit, self.request.user, "delete", medicine=medicine,
                delta=-instance.quantity, comment=f"Упаковка з терміном придатності до {instance.expires_on}",
            )
            instance.delete()
        logger.info("Package deleted: package_id=%s user_id=%s", package_id, self.request.user.pk)


class MedicineUsageView(APIView):
    permission_classes = [IsAuthenticated]

    def get_medicine(self):
        user = self.request.user
        kits = Kit.objects.filter(Q(owner=user) | Q(members=user)).distinct()
        kit = get_object_or_404(kits, pk=self.kwargs["kit_pk"])
        return get_object_or_404(Medicine.objects.select_related("kit"), kit=kit, pk=self.kwargs["medicine_pk"])

    @extend_schema(
        parameters=[KIT_ID, MEDICINE_ID],
        request=UsageRequestSerializer,
        responses={
            200: UsageResponseSerializer,
            400: OpenApiResponse(description="Невалідні дані або недостатньо залишку"),
            404: OpenApiResponse(description="Аптечку або препарат не знайдено"),
            409: OpenApiResponse(description="Залишок змінився, спробуйте ще раз"),
        },
    )
    def post(self, request, kit_pk, medicine_pk):
        medicine = self.get_medicine()
        serializer = UsageRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        amount = serializer.validated_data["amount"]
        try:
            used = register_usage(medicine, request.user, amount, serializer.validated_data["comment"])
        except InsufficientStock as error:
            logger.warning("Usage rejected: medicine_id=%s user_id=%s status=400", medicine.pk, request.user.pk)
            return Response(
                {"detail": "Недостатньо залишку.", "available": error.available},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except StockChanged:
            logger.warning("Usage rejected: medicine_id=%s user_id=%s status=409", medicine.pk, request.user.pk)
            return Response(
                {"detail": "Залишок змінився, спробуйте ще раз."},
                status=status.HTTP_409_CONFLICT,
            )
        remaining = usable_packages(medicine).aggregate(total=Sum("quantity"))["total"] or 0
        logger.info(
            "Medicine used: medicine_id=%s amount=%s user_id=%s", medicine.pk, amount, request.user.pk,
        )
        data = {
            "medicine": medicine.pk,
            "amount": amount,
            "remaining": remaining,
            "used": [
                {"package": package.pk, "amount": take, "expires_on": package.expires_on}
                for package, take in used
            ],
        }
        return Response(UsageResponseSerializer(data).data)
