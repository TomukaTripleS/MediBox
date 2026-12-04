from rest_framework import serializers

from .models import Operation


class OperationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Operation
        fields = [
            "id", "kit", "medicine", "package", "user", "type", "delta",
            "quantity_after", "comment", "medicine_name", "created_at",
        ]
        read_only_fields = fields
