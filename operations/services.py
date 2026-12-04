from django.core.exceptions import ValidationError

from .models import Operation


def log_operation(kit, user, type, medicine=None, package=None, delta=0, comment=""):
    if package is not None:
        if medicine is not None and package.medicine_id != medicine.pk:
            raise ValidationError("Упаковка не належить цьому препарату.")
        medicine = package.medicine
    if medicine is not None and medicine.kit_id != kit.pk:
        raise ValidationError("Препарат не належить цій аптечці.")

    operation = Operation(
        kit=kit,
        user=user,
        type=type,
        medicine=medicine,
        package=package,
        delta=delta,
        quantity_after=package.quantity if package is not None else None,
        medicine_name=medicine.name if medicine is not None else "",
        comment=comment,
    )
    operation.full_clean()
    operation.save()
    return operation
