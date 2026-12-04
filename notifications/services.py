from datetime import timedelta

from django.db.models import F, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from medicines.models import Medicine, Package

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

    return created_count + check_low_stock(today)


def check_low_stock(today):
    usable = Q(packages__expires_on__gte=today)
    medicines = Medicine.objects.annotate(
        total=Coalesce(Sum("packages__quantity", filter=usable), 0),
    ).filter(total__lt=F("min_quantity")).select_related("kit").prefetch_related("kit__members")
    created_count = 0

    for medicine in medicines:
        kit = medicine.kit
        message = f"{medicine.name}: залишилось {medicine.total}, мінімум {medicine.min_quantity}."
        recipients = {member.pk for member in kit.members.all()}
        recipients.add(kit.owner_id)
        for recipient_id in recipients:
            _, created = Notification.objects.get_or_create(
                recipient_id=recipient_id,
                medicine=medicine,
                package=None,
                kind=Notification.Kind.LOW_STOCK,
                event_key=f"low_stock:{today.isoformat()}",
                defaults={"kit": kit, "message": message},
            )
            created_count += int(created)

    return created_count
