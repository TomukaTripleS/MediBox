from django.conf import settings
from django.db import models


class Kit(models.Model):
    name = models.CharField(max_length=150)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="owned_kits")
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="shared_kits")


class Invitation(models.Model):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    STATUSES = [(PENDING, "Очікує"), (ACCEPTED, "Прийнято"), (DECLINED, "Відхилено")]

    kit = models.ForeignKey(Kit, on_delete=models.CASCADE, related_name="invitations")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="invitations")
    status = models.CharField(max_length=10, choices=STATUSES, default=PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["kit", "user"],
                condition=models.Q(status="pending"),
                name="unique_pending_invitation",
            ),
        ]
