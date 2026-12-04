from django.db import transaction
from django.db.models import F
from django.utils import timezone

from operations.services import log_operation

from .models import Package, Usage


class InsufficientStock(Exception):
    def __init__(self, available):
        super().__init__(f"Недостатньо залишку. Доступно: {available}.")
        self.available = available


class StockChanged(Exception):
    def __init__(self):
        super().__init__("Залишок змінився, спробуйте ще раз.")


def usable_packages(medicine):
    return Package.objects.filter(
        medicine=medicine, quantity__gt=0, expires_on__gte=timezone.localdate(),
    ).order_by("expires_on", "id")


def register_usage(medicine, user, amount, comment=""):
    used = []
    with transaction.atomic():
        packages = list(usable_packages(medicine))
        available = sum(package.quantity for package in packages)
        if available < amount:
            raise InsufficientStock(available)
        left = amount
        for package in packages:
            if left == 0:
                break
            take = min(left, package.quantity)
            updated = Package.objects.filter(pk=package.pk, quantity__gte=take).update(
                quantity=F("quantity") - take,
            )
            if not updated:
                raise StockChanged()
            package.refresh_from_db()
            Usage.objects.create(package=package, user=user, amount=take)
            log_operation(medicine.kit, user, "use", package=package, delta=-take, comment=comment)
            used.append((package, take))
            left -= take
    return used
