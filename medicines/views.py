import logging

from django.db import transaction
from django.db.models import F, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from kits.models import Kit

from .models import Medicine, Package, Usage
from .serializers import MedicineSerializer, PackageSerializer, UsageSerializer, UseSerializer

logger = logging.getLogger(__name__)

KIT_ID = OpenApiParameter("kit_pk", int, OpenApiParameter.PATH)
SEARCH = OpenApiParameter("search", str, description="Частина назви препарату")
KIT_ONLY = extend_schema(parameters=[KIT_ID])


class KitMixin:
    permission_classes = [IsAuthenticated]

    def get_kit(self):
        user = self.request.user
        kits = Kit.objects.filter(Q(owner=user) | Q(members=user)).distinct()
        return get_object_or_404(kits, pk=self.kwargs["kit_pk"])

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if not getattr(self, "swagger_fake_view", False):
            context["kit"] = self.get_kit()
        return context

    def check_owner(self, kit, message):
        if kit.owner_id != self.request.user.id:
            raise PermissionDenied(message)


@extend_schema_view(
    list=extend_schema(parameters=[KIT_ID, SEARCH]),
    create=KIT_ONLY, retrieve=KIT_ONLY, update=KIT_ONLY, partial_update=KIT_ONLY, destroy=KIT_ONLY,
)
class MedicineViewSet(KitMixin, viewsets.ModelViewSet):
    serializer_class = MedicineSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Medicine.objects.none()
        medicines = Medicine.objects.filter(kit=self.get_kit())
        search = self.request.query_params.get("search", "").strip()
        if search:
            medicines = medicines.filter(search_name__contains=search.lower())
        return medicines

    def perform_create(self, serializer):
        medicine = serializer.save(kit=self.get_kit())
        logger.info("Medicine created: medicine_id=%s user_id=%s", medicine.pk, self.request.user.pk)

    def perform_update(self, serializer):
        medicine = serializer.save()
        logger.info("Medicine updated: medicine_id=%s user_id=%s", medicine.pk, self.request.user.pk)

    def perform_destroy(self, instance):
        self.check_owner(instance.kit, "Видаляти препарати може лише власник аптечки.")
        medicine_id = instance.pk
        instance.delete()
        logger.info("Medicine deleted: medicine_id=%s user_id=%s", medicine_id, self.request.user.pk)


@extend_schema_view(
    list=KIT_ONLY, create=KIT_ONLY, retrieve=KIT_ONLY, update=KIT_ONLY, partial_update=KIT_ONLY, destroy=KIT_ONLY,
)
class PackageViewSet(KitMixin, viewsets.ModelViewSet):
    serializer_class = PackageSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Package.objects.none()
        return Package.objects.filter(medicine__kit=self.get_kit())

    def perform_create(self, serializer):
        package = serializer.save()
        logger.info("Package created: package_id=%s user_id=%s", package.pk, self.request.user.pk)

    def perform_update(self, serializer):
        package = serializer.save()
        logger.info("Package updated: package_id=%s user_id=%s", package.pk, self.request.user.pk)

    def perform_destroy(self, instance):
        self.check_owner(instance.medicine.kit, "Видаляти упаковки може лише власник аптечки.")
        package_id = instance.pk
        instance.delete()
        logger.info("Package deleted: package_id=%s user_id=%s", package_id, self.request.user.pk)

    @extend_schema(parameters=[KIT_ID], request=UseSerializer, responses=PackageSerializer)
    @action(detail=True, methods=["post"])
    def use(self, request, kit_pk=None, pk=None):
        package = self.get_object()
        serializer = UseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        amount = serializer.validated_data["amount"]
        with transaction.atomic():
            updated = Package.objects.filter(pk=package.pk, quantity__gte=amount).update(quantity=F("quantity") - amount)
            if not updated:
                raise ValidationError({"amount": ["Недостатньо залишку в упаковці."]})
            Usage.objects.create(package=package, user=request.user, amount=amount)
        package.refresh_from_db()
        logger.info("Package used: package_id=%s amount=%s user_id=%s", package.pk, amount, request.user.pk)
        return Response(PackageSerializer(package).data)


@extend_schema_view(list=KIT_ONLY, retrieve=KIT_ONLY)
class UsageViewSet(KitMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = UsageSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Usage.objects.none()
        return Usage.objects.filter(package__medicine__kit=self.get_kit()).select_related("package__medicine")
