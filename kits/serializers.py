from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from .models import Invitation, Kit

ONLY_INVITES = "Нових учасників додають через запрошення."


class KitSerializer(serializers.ModelSerializer):
    class Meta:
        model = Kit
        fields = ["id", "name", "owner", "members"]
        read_only_fields = ["id", "owner"]

    def validate_members(self, value):
        if self.instance is None:
            if value:
                raise serializers.ValidationError(ONLY_INVITES)
            return value
        if self.instance.owner_id != self.context["request"].user.id:
            raise PermissionDenied("Лише власник може змінювати учасників.")
        if not set(value) <= set(self.instance.members.all()):
            raise serializers.ValidationError(ONLY_INVITES)
        return value


class InviteSerializer(serializers.Serializer):
    username = serializers.CharField(required=False)
    user_id = serializers.IntegerField(required=False)

    def validate(self, attrs):
        if len(attrs) != 1:
            raise serializers.ValidationError("Вкажіть username або user_id.")
        kit = self.context["kit"]
        lookup = {"pk": attrs["user_id"]} if "user_id" in attrs else {"username": attrs["username"]}
        user = get_user_model().objects.filter(**lookup).first()
        if user is None:
            raise serializers.ValidationError("Користувача не знайдено.")
        if user.pk == kit.owner_id or kit.members.filter(pk=user.pk).exists():
            raise serializers.ValidationError("Користувач уже має доступ до аптечки.")
        if kit.invitations.filter(user=user, status=Invitation.PENDING).exists():
            raise serializers.ValidationError("Запрошення вже надіслано.")
        return {"user": user}


class InvitationSerializer(serializers.ModelSerializer):
    kit_name = serializers.CharField(source="kit.name", read_only=True)

    class Meta:
        model = Invitation
        fields = ["id", "kit", "kit_name", "user", "status", "created_at"]
        read_only_fields = fields
