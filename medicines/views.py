import logging

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated

from kits.models import Kit
from operations.services import log_operation

from .models import Medicine, Package
from .serializers import MedicineSerializer, PackageSerializer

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
        medicine = serializer.save(kit=self.get_kit())
        logger.info("Medicine created: medicine_id=%s user_id=%s", medicine.pk, self.request.user.pk)

    def perform_update(self, serializer):
        medicine = serializer.save()
        logger.info("Medicine updated: medicine_id=%s user_id=%s", medicine.pk, self.request.user.pk)

    def perform_destroy(self, instance):
        if instance.kit.owner_id != self.request.user.id:
            raise PermissionDenied("Видаляти препарати може лише власник аптечки.")
        medicine_id = instance.pk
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
