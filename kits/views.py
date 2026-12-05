import logging

from django.db import IntegrityError, transaction
from django.db.models import Q
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Invitation, Kit
from .permissions import KitPermission
from .serializers import InvitationSerializer, InviteSerializer, KitSerializer

logger = logging.getLogger(__name__)


class ErrorSerializer(serializers.Serializer):
    detail = serializers.CharField()


class ValidationErrorSerializer(serializers.Serializer):
    name = serializers.ListField(child=serializers.CharField(), required=False)
    members = serializers.ListField(child=serializers.CharField(), required=False)
    non_field_errors = serializers.ListField(child=serializers.CharField(), required=False)


UNAUTHORIZED = OpenApiResponse(ErrorSerializer, description="Відсутній або недійсний access-токен.")
NOT_FOUND = OpenApiResponse(ErrorSerializer, description="Аптечка не існує або недоступна користувачу.")
FORBIDDEN = OpenApiResponse(ErrorSerializer, description="Дія доступна лише власнику аптечки.")
INVALID = OpenApiResponse(ValidationErrorSerializer, description="Некоректна назва або спроба додати учасника без запрошення.")
INVITE_INVALID = OpenApiResponse(description="Вкажіть username або user_id; користувача не знайдено, він уже має доступ або запрошення вже надіслано.")
ANSWERED = OpenApiResponse(description="Запрошення вже оброблено.")
NO_INVITATION = OpenApiResponse(ErrorSerializer, description="Запрошення не існує або адресоване іншому користувачу.")
WRITE_EXAMPLE = OpenApiExample("Аптечка", value={"name": "Домашня аптечка", "members": []}, request_only=True)


@extend_schema_view(
    list=extend_schema(summary="Мої аптечки", description="Лише власні аптечки та аптечки, до яких вас додали. Параметрів запиту немає.", responses={200: KitSerializer(many=True), 401: UNAUTHORIZED}),
    retrieve=extend_schema(summary="Перегляд аптечки", responses={200: KitSerializer, 401: UNAUTHORIZED, 404: NOT_FOUND}),
    create=extend_schema(summary="Створення аптечки", description="Власником автоматично стає поточний користувач. Учасників додають через запрошення, тому members має бути порожнім.", examples=[WRITE_EXAMPLE], responses={201: KitSerializer, 400: INVALID, 401: UNAUTHORIZED}),
    update=extend_schema(summary="Заміна даних аптечки", description="name обов’язкове. Якщо members пропущено, склад зберігається. Учасник може змінювати назву; поле members може надсилати лише власник і лише щоб прибрати учасників. Власник незмінний.", examples=[WRITE_EXAMPLE], responses={200: KitSerializer, 400: INVALID, 401: UNAUTHORIZED, 403: FORBIDDEN, 404: NOT_FOUND}),
    partial_update=extend_schema(summary="Часткове редагування аптечки", description="Передавайте лише змінені поля. Учасник може змінювати назву; поле members може надсилати лише власник і лише щоб прибрати учасників. Власник незмінний.", examples=[OpenApiExample("Нова назва", value={"name": "Сімейна аптечка"}, request_only=True)], responses={200: KitSerializer, 400: INVALID, 401: UNAUTHORIZED, 403: FORBIDDEN, 404: NOT_FOUND}),
    destroy=extend_schema(summary="Видалення аптечки", description="Лише власник може видалити аптечку.", responses={204: None, 401: UNAUTHORIZED, 403: FORBIDDEN, 404: NOT_FOUND}),
)
class KitViewSet(viewsets.ModelViewSet):
    serializer_class = KitSerializer
    permission_classes = [IsAuthenticated, KitPermission]
    queryset = Kit.objects.all()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Kit.objects.none()
        return Kit.objects.filter(Q(owner=self.request.user) | Q(members=self.request.user)).distinct().order_by("id")

    def perform_create(self, serializer):
        kit = serializer.save(owner=self.request.user)
        logger.info("Kit created: kit_id=%s user_id=%s", kit.pk, self.request.user.pk)

    def perform_update(self, serializer):
        kit = serializer.save()
        logger.info("Kit updated: kit_id=%s user_id=%s", kit.pk, self.request.user.pk)

    def perform_destroy(self, instance):
        kit_id = instance.pk
        instance.delete()
        logger.info("Kit deleted: kit_id=%s user_id=%s", kit_id, self.request.user.pk)

    @extend_schema(
        summary="Запросити користувача",
        request=InviteSerializer,
        responses={201: InvitationSerializer, 400: INVITE_INVALID, 401: UNAUTHORIZED, 403: FORBIDDEN, 404: NOT_FOUND},
    )
    @action(detail=True, methods=["post"])
    def invite(self, request, pk=None):
        kit = self.get_object()
        if kit.owner_id != request.user.id:
            raise PermissionDenied("Запрошувати може лише власник аптечки.")
        serializer = InviteSerializer(data=request.data, context={"kit": kit})
        serializer.is_valid(raise_exception=True)
        try:
            invitation = Invitation.objects.create(kit=kit, user=serializer.validated_data["user"])
        except IntegrityError:
            raise ValidationError({"non_field_errors": ["Запрошення вже надіслано."]})
        logger.info("Invitation created: invitation_id=%s kit_id=%s user_id=%s", invitation.pk, kit.pk, request.user.pk)
        return Response(InvitationSerializer(invitation).data, status=status.HTTP_201_CREATED)

    def handle_exception(self, exc):
        response = super().handle_exception(exc)
        logger.warning(
            "Kit request rejected: action=%s user_id=%s status=%s",
            self.action, self.request.user.pk, response.status_code,
        )
        return response


@extend_schema_view(
    list=extend_schema(summary="Мої запрошення", responses={200: InvitationSerializer(many=True), 401: UNAUTHORIZED}),
    retrieve=extend_schema(summary="Перегляд запрошення", responses={200: InvitationSerializer, 401: UNAUTHORIZED, 404: NO_INVITATION}),
)
class InvitationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = InvitationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Invitation.objects.none()
        return Invitation.objects.filter(user=self.request.user).select_related("kit")

    def answer(self, new_status):
        invitation = self.get_object()
        with transaction.atomic():
            updated = Invitation.objects.filter(pk=invitation.pk, status=Invitation.PENDING).update(status=new_status)
            if not updated:
                raise ValidationError({"status": ["Запрошення вже оброблено."]})
            if new_status == Invitation.ACCEPTED:
                invitation.kit.members.add(invitation.user)
        invitation.refresh_from_db()
        logger.info("Invitation %s: invitation_id=%s user_id=%s", new_status, invitation.pk, self.request.user.pk)
        return Response(InvitationSerializer(invitation).data)

    @extend_schema(summary="Прийняти запрошення", request=None, responses={200: InvitationSerializer, 400: ANSWERED, 401: UNAUTHORIZED, 404: NO_INVITATION})
    @action(detail=True, methods=["post"])
    def accept(self, request, pk=None):
        return self.answer(Invitation.ACCEPTED)

    @extend_schema(summary="Відхилити запрошення", request=None, responses={200: InvitationSerializer, 400: ANSWERED, 401: UNAUTHORIZED, 404: NO_INVITATION})
    @action(detail=True, methods=["post"])
    def decline(self, request, pk=None):
        return self.answer(Invitation.DECLINED)
