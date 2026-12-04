from datetime import date, timedelta

import pytest
from django.db import IntegrityError, transaction

from medicines.models import Medicine, Package
from notifications.models import Notification
from notifications.services import run_checks

pytestmark = pytest.mark.django_db
TODAY = date(2027, 1, 1)
FAR = TODAY + timedelta(days=100)


@pytest.fixture
def medicine(kit):
    medicine = Medicine.objects.create(kit=kit, name="Ібупрофен", form="tablet", unit="pcs", min_quantity=10)
    Package.objects.create(medicine=medicine, quantity=6, expires_on=FAR)
    return medicine


def test_low_stock_for_owner_and_members(users, medicine):
    assert run_checks(TODAY) == 2
    notification = Notification.objects.get(recipient=users["member"])
    assert notification.kind == "low_stock"
    assert notification.event_key == "low_stock:2027-01-01"
    assert (notification.medicine, notification.package) == (medicine, None)
    assert notification.message == "Ібупрофен: залишилось 6, мінімум 10."
    assert not Notification.objects.filter(recipient=users["outsider"]).exists()


@pytest.mark.parametrize("left, notified", [(9, True), (10, False), (11, False)])
def test_threshold(medicine, left, notified):
    medicine.packages.update(quantity=left)
    assert run_checks(TODAY) == (2 if notified else 0)


def test_zero_min_quantity_turns_check_off(kit):
    Medicine.objects.create(kit=kit, name="Аспірин", form="tablet", unit="pcs")
    assert run_checks(TODAY) == 0


def test_medicine_without_packages(kit):
    Medicine.objects.create(kit=kit, name="Аспірин", form="tablet", unit="pcs", min_quantity=1)
    assert run_checks(TODAY) == 2
    assert Notification.objects.first().message == "Аспірин: залишилось 0, мінімум 1."


@pytest.mark.parametrize("days, notified", [(-1, True), (0, False)])
def test_expired_packages_are_not_counted(medicine, days, notified):
    Package.objects.create(medicine=medicine, quantity=50, expires_on=TODAY + timedelta(days=days))
    run_checks(TODAY)
    assert Notification.objects.filter(kind="low_stock").exists() == notified


def test_each_medicine_is_notified(kit, medicine):
    other = Medicine.objects.create(kit=kit, name="Аспірин", form="tablet", unit="pcs", min_quantity=10)
    Package.objects.create(medicine=other, quantity=6, expires_on=FAR)
    assert run_checks(TODAY) == 4
    assert set(Notification.objects.values_list("medicine_id", flat=True)) == {medicine.id, other.id}


def test_one_reminder_per_day(medicine):
    assert run_checks(TODAY) == 2
    medicine.packages.update(quantity=4)
    assert run_checks(TODAY) == 0
    assert run_checks(TODAY + timedelta(days=1)) == 2
    medicine.packages.update(quantity=20)
    assert run_checks(TODAY + timedelta(days=2)) == 0
    medicine.packages.update(quantity=6)
    assert run_checks(TODAY + timedelta(days=3)) == 2
    assert Notification.objects.count() == 6


def test_database_rejects_duplicate(medicine):
    run_checks(TODAY)
    notification = Notification.objects.first()
    notification.pk = None
    with pytest.raises(IntegrityError), transaction.atomic():
        notification.save(force_insert=True)


@pytest.mark.parametrize("role", ["owner", "member"])
def test_set_min_quantity(auth_client, kit, medicine, role):
    url = f"/api/kits/{kit.id}/medicines/{medicine.id}/"
    response = auth_client(role).patch(url, {"min_quantity": 3}, format="json")
    assert response.status_code == 200
    assert response.data["min_quantity"] == 3


@pytest.mark.parametrize("value", [-1, "багато", None])
def test_invalid_min_quantity(auth_client, kit, medicine, value):
    url = f"/api/kits/{kit.id}/medicines/{medicine.id}/"
    assert auth_client("owner").patch(url, {"min_quantity": value}, format="json").status_code == 400
    medicine.refresh_from_db()
    assert medicine.min_quantity == 10


def test_outsider_and_anonymous_cannot_set(auth_client, client, kit, medicine):
    url = f"/api/kits/{kit.id}/medicines/{medicine.id}/"
    assert auth_client("outsider").patch(url, {"min_quantity": 1}, format="json").status_code == 404
    assert client.patch(url, {"min_quantity": 1}, format="json").status_code == 401
    medicine.refresh_from_db()
    assert medicine.min_quantity == 10
