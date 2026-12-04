from datetime import timedelta

import pytest
from django.utils import timezone

from kits.models import Kit
from medicines.models import Medicine, Package, Usage
from operations.models import Operation

pytestmark = pytest.mark.django_db


def days(n):
    return timezone.localdate() + timedelta(days=n)


@pytest.fixture
def medicine(kit):
    return Medicine.objects.create(kit=kit, name="Парацетамол", form="tablet", unit="pcs")


def use_url(kit, medicine):
    return f"/api/kits/{kit.id}/medicines/{medicine.id}/use/"


def quantities(*packages):
    return [Package.objects.get(pk=package.pk).quantity for package in packages]


@pytest.mark.parametrize("role", ["owner", "member"])
def test_use_from_one_package(auth_client, users, kit, medicine, role):
    package = Package.objects.create(medicine=medicine, quantity=10, expires_on=days(30))
    response = auth_client(role).post(use_url(kit, medicine), {"amount": 3, "comment": "Головний біль"}, format="json")
    assert response.status_code == 200
    assert quantities(package) == [7]
    usage = Usage.objects.get()
    assert (usage.package, usage.user, usage.amount) == (package, users[role], 3)
    operation = Operation.objects.get()
    assert operation.type == "use"
    assert operation.package == package
    assert operation.user == users[role]
    assert (operation.delta, operation.quantity_after) == (-3, 7)
    assert operation.comment == "Головний біль"


def test_fefo_order(auth_client, kit, medicine):
    later = Package.objects.create(medicine=medicine, quantity=5, expires_on=days(60))
    sooner = Package.objects.create(medicine=medicine, quantity=3, expires_on=days(10))
    middle = Package.objects.create(medicine=medicine, quantity=4, expires_on=days(30))
    response = auth_client("owner").post(use_url(kit, medicine), {"amount": 6}, format="json")
    assert response.status_code == 200
    assert quantities(sooner, middle, later) == [0, 1, 5]
    assert list(Usage.objects.order_by("id").values_list("package", "amount")) == [(sooner.id, 3), (middle.id, 3)]
    operations = Operation.objects.order_by("id").values_list("package", "delta", "quantity_after")
    assert list(operations) == [(sooner.id, -3, 0), (middle.id, -3, 1)]


def test_expired_package_is_skipped(auth_client, kit, medicine):
    expired = Package.objects.create(medicine=medicine, quantity=10, expires_on=days(-1))
    today = Package.objects.create(medicine=medicine, quantity=2, expires_on=days(0))
    fresh = Package.objects.create(medicine=medicine, quantity=5, expires_on=days(20))
    response = auth_client("owner").post(use_url(kit, medicine), {"amount": 4}, format="json")
    assert response.status_code == 200
    assert quantities(expired, today, fresh) == [10, 0, 3]


def test_expired_stock_is_not_available(auth_client, kit, medicine):
    expired = Package.objects.create(medicine=medicine, quantity=10, expires_on=days(-1))
    response = auth_client("owner").post(use_url(kit, medicine), {"amount": 1}, format="json")
    assert response.status_code == 400
    assert response.data["available"] == 0
    assert quantities(expired) == [10]


def test_empty_packages_are_ignored(auth_client, kit, medicine):
    empty = Package.objects.create(medicine=medicine, quantity=0, expires_on=days(1))
    full = Package.objects.create(medicine=medicine, quantity=5, expires_on=days(20))
    response = auth_client("owner").post(use_url(kit, medicine), {"amount": 2}, format="json")
    assert response.status_code == 200
    assert [item["package"] for item in response.data["used"]] == [full.id]
    assert quantities(empty, full) == [0, 3]
    assert not Usage.objects.filter(package=empty).exists()


def test_insufficient_stock(auth_client, kit, medicine):
    first = Package.objects.create(medicine=medicine, quantity=3, expires_on=days(10))
    second = Package.objects.create(medicine=medicine, quantity=4, expires_on=days(20))
    response = auth_client("owner").post(use_url(kit, medicine), {"amount": 8}, format="json")
    assert response.status_code == 400
    assert response.data["detail"] == "Недостатньо залишку."
    assert response.data["available"] == 7
    assert quantities(first, second) == [3, 4]
    assert not Usage.objects.exists()
    assert not Operation.objects.exists()


@pytest.mark.parametrize("data", [
    {},
    {"amount": 0},
    {"amount": -2},
    {"amount": "два"},
    {"amount": 1, "comment": "x" * 256},
])
def test_invalid_data(auth_client, kit, medicine, data):
    package = Package.objects.create(medicine=medicine, quantity=5, expires_on=days(10))
    response = auth_client("owner").post(use_url(kit, medicine), data, format="json")
    assert response.status_code == 400
    assert quantities(package) == [5]
    assert not Usage.objects.exists()


def test_outsider_gets_404(auth_client, kit, medicine):
    package = Package.objects.create(medicine=medicine, quantity=5, expires_on=days(10))
    response = auth_client("outsider").post(use_url(kit, medicine), {"amount": 1}, format="json")
    assert response.status_code == 404
    assert quantities(package) == [5]
    assert not Usage.objects.exists()


def test_medicine_from_other_kit_is_404(auth_client, users, kit):
    other = Kit.objects.create(name="Дача", owner=users["owner"])
    foreign = Medicine.objects.create(kit=other, name="Ібупрофен", form="tablet", unit="pcs")
    package = Package.objects.create(medicine=foreign, quantity=5, expires_on=days(10))
    response = auth_client("owner").post(use_url(kit, foreign), {"amount": 1}, format="json")
    assert response.status_code == 404
    assert quantities(package) == [5]


def test_requires_token(client, kit, medicine):
    assert client.post(use_url(kit, medicine), {"amount": 1}, format="json").status_code == 401


def test_response(auth_client, kit, medicine):
    first = Package.objects.create(medicine=medicine, quantity=3, expires_on=days(10))
    second = Package.objects.create(medicine=medicine, quantity=5, expires_on=days(20))
    Package.objects.create(medicine=medicine, quantity=9, expires_on=days(-5))
    response = auth_client("member").post(use_url(kit, medicine), {"amount": 4}, format="json")
    assert response.data == {
        "medicine": medicine.id,
        "amount": 4,
        "remaining": 4,
        "used": [
            {"package": first.id, "amount": 3, "expires_on": days(10).isoformat()},
            {"package": second.id, "amount": 1, "expires_on": days(20).isoformat()},
        ],
    }


def test_concurrent_change_returns_409(auth_client, kit, medicine, monkeypatch):
    first = Package.objects.create(medicine=medicine, quantity=3, expires_on=days(10))
    second = Package.objects.create(medicine=medicine, quantity=5, expires_on=days(20))
    original_filter = Package.objects.filter
    seen = []

    def filter_with_race(*args, **kwargs):
        if kwargs.get("pk") == second.pk and "quantity__gte" in kwargs and not seen:
            seen.append(Package.objects.get(pk=first.pk).quantity)
            original_filter(pk=second.pk).update(quantity=1)
        return original_filter(*args, **kwargs)

    monkeypatch.setattr(Package.objects, "filter", filter_with_race)
    response = auth_client("owner").post(use_url(kit, medicine), {"amount": 6}, format="json")
    monkeypatch.undo()

    assert seen == [0]
    assert response.status_code == 409
    assert response.data["detail"] == "Залишок змінився, спробуйте ще раз."
    assert quantities(first, second) == [3, 5]
    assert all(quantity >= 0 for quantity in Package.objects.values_list("quantity", flat=True))
    assert not Usage.objects.exists()
    assert not Operation.objects.exists()


def test_failure_in_log_rolls_back_everything(auth_client, kit, medicine, monkeypatch):
    first = Package.objects.create(medicine=medicine, quantity=3, expires_on=days(10))
    second = Package.objects.create(medicine=medicine, quantity=5, expires_on=days(20))
    calls = []

    def log_operation(*args, **kwargs):
        calls.append(kwargs["delta"])
        if len(calls) == 2:
            raise RuntimeError("log failed")

    monkeypatch.setattr("medicines.services.log_operation", log_operation)
    with pytest.raises(RuntimeError):
        auth_client("owner").post(use_url(kit, medicine), {"amount": 6}, format="json")

    assert calls == [-3, -3]
    assert quantities(first, second) == [3, 5]
    assert not Usage.objects.exists()
