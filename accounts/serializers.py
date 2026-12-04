from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)

    class Meta:
        model = get_user_model()
        fields = ["id", "username", "password"]

    def validate_username(self, value):
        username = get_user_model().normalize_username(value)
        if get_user_model().objects.filter(username=username).exists():
            raise serializers.ValidationError("Користувач з таким іменем уже існує.")
        return username

    def validate(self, attrs):
        try:
            validate_password(attrs["password"], get_user_model()(username=attrs["username"]))
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": list(error.messages)})
        return attrs

    def create(self, validated_data):
        return get_user_model().objects.create_user(**validated_data)
