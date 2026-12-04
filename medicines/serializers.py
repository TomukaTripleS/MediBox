from rest_framework import serializers

from .models import Medicine, Package


class MedicineSerializer(serializers.ModelSerializer):
    class Meta:
        model = Medicine
        fields = ["id", "name", "form", "unit", "min_quantity"]

    def validate(self, attrs):
        name = attrs.get("name", getattr(self.instance, "name", ""))
        form = attrs.get("form", getattr(self.instance, "form", ""))
        same = Medicine.objects.filter(kit=self.context["kit"], search_name=name.lower(), form=form)
        if self.instance:
            same = same.exclude(pk=self.instance.pk)
        if same.exists():
            raise serializers.ValidationError("Такий препарат уже є в цій аптечці.")
        return attrs


class PackageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Package
        fields = ["id", "quantity", "expires_on"]

    def validate_quantity(self, value):
        if self.instance is None and value < 1:
            raise serializers.ValidationError("Кількість у новій упаковці має бути не менше 1.")
        return value


class UsageRequestSerializer(serializers.Serializer):
    amount = serializers.IntegerField(min_value=1)
    comment = serializers.CharField(max_length=255, allow_blank=True, default="")


class UsedPackageSerializer(serializers.Serializer):
    package = serializers.IntegerField()
    amount = serializers.IntegerField()
    expires_on = serializers.DateField()


class UsageResponseSerializer(serializers.Serializer):
    medicine = serializers.IntegerField()
    amount = serializers.IntegerField()
    remaining = serializers.IntegerField()
    used = UsedPackageSerializer(many=True)
