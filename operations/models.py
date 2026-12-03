from django.conf import settings
from django.db import models


class Operation(models.Model):
    class Type(models.TextChoices):
        ADD = "add", "Додавання"
        EDIT = "edit", "Редагування"
        USE = "use", "Використання"
        DELETE = "delete", "Видалення"

    kit = models.ForeignKey("kits.Kit", on_delete=models.CASCADE, related_name="operations")
    medicine = models.ForeignKey(
        "medicines.Medicine", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="operations",
    )
    package = models.ForeignKey(
        "medicines.Package", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="operations",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="operations",
    )
    type = models.CharField(max_length=10, choices=Type.choices)
    delta = models.IntegerField(default=0)
    quantity_after = models.PositiveIntegerField(null=True, blank=True)
    comment = models.TextField(blank=True)
    medicine_name = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
