from rest_framework import serializers

from .models import Medicine, Package


class MedicineSerializer(serializers.ModelSerializer):
    class Meta:
        model = Medicine
        fields = ["id", "name", "form", "unit"]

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
        fields = ["id", "medicine", "quantity", "expires_on"]

    def validate_medicine(self, medicine):
        if medicine.kit_id != self.context["kit"].id:
            raise serializers.ValidationError("Такого препарату немає в цій аптечці.")
        return medicine
