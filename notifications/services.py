from datetime import timedelta

from django.utils import timezone

from medicines.models import Package

from .models import Notification


def run_checks(today=None):
    if today is None:
        today = timezone.localdate()
    packages = Package.objects.filter(
        quantity__gt=0, expires_on__lte=today + timedelta(days=7),
    ).select_related("medicine__kit").prefetch_related("medicine__kit__members")
    created_count = 0

    for package in packages:
        medicine = package.medicine
        kit = medicine.kit
        if package.expires_on < today:
            kind = Notification.Kind.EXPIRED
            event_key = f"expired:{package.expires_on.isoformat()}"
            message = f"{medicine.name}: термін придатності минув {package.expires_on}."
        else:
            kind = Notification.Kind.EXPIRING
            event_key = f"expires_7d:{package.expires_on.isoformat()}"
            message = f"{medicine.name}: термін придатності спливає {package.expires_on}."

        recipients = {member.pk for member in kit.members.all()}
        recipients.add(kit.owner_id)
        for recipient_id in recipients:
            _, created = Notification.objects.get_or_create(
                recipient_id=recipient_id,
                package=package,
                kind=kind,
                event_key=event_key,
                defaults={"kit": kit, "medicine": medicine, "message": message},
            )
            created_count += int(created)

    return created_count
