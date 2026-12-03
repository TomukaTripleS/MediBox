from django.conf import settings
from django.db import models


class Notification(models.Model):
    class Kind(models.TextChoices):
        EXPIRING = "expiring", "Термін придатності спливає"
        EXPIRED = "expired", "Термін придатності минув"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications",
    )
    kit = models.ForeignKey("kits.Kit", on_delete=models.CASCADE, related_name="notifications")
    medicine = models.ForeignKey(
        "medicines.Medicine", on_delete=models.CASCADE, related_name="notifications",
    )
    package = models.ForeignKey(
        "medicines.Package", on_delete=models.CASCADE, related_name="notifications",
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    event_key = models.CharField(max_length=50)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["recipient", "package", "kind", "event_key"],
                name="unique_package_notification",
            ),
        ]
