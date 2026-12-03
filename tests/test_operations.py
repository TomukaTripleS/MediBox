from datetime import date

import pytest
from django.core.exceptions import ValidationError

from kits.models import Kit
from medicines.models import Medicine, Package
from operations.models import Operation
from operations.services import log_operation

pytestmark = pytest.mark.django_db


@pytest.fixture
def package(kit):
    medicine = Medicine.objects.create(kit=kit, name="Парацетамол", form="tablet", unit="pcs")
    return Package.objects.create(medicine=medicine, quantity=8, expires_on=date(2027, 1, 1))


def test_log_operation(kit, users, package):
    log_operation(kit, users["member"], "use", package=package, delta=-2)
    operation = Operation.objects.get()
    assert operation.kit == kit
    assert operation.user == users["member"]
    assert operation.package == package
    assert operation.type == "use"
    assert operation.delta == -2
    assert operation.quantity_after == 8
    assert operation.medicine_name == "Парацетамол"


def test_invalid_type(kit, users):
    with pytest.raises(ValidationError):
        log_operation(kit, users["owner"], "unknown")
    assert not Operation.objects.exists()


def test_medicine_from_other_kit(kit, users, package):
    other = Kit.objects.create(name="Інша", owner=users["owner"])
    with pytest.raises(ValidationError):
        log_operation(other, users["owner"], "add", package=package)
    assert not Operation.objects.exists()


def test_history_survives_deletion(kit, users, package):
    operation = log_operation(kit, users["owner"], "delete", package=package)
    package.medicine.delete()
    operation.refresh_from_db()
    assert operation.medicine is None
    assert operation.package is None
    assert operation.medicine_name == "Парацетамол"
    assert operation.quantity_after == 8


@pytest.mark.parametrize("role", ["owner", "member"])
def test_history_list(auth_client, kit, users, role):
    first = log_operation(kit, users["owner"], "add")
    second = log_operation(kit, users["owner"], "edit")
    other = Kit.objects.create(name="Інша", owner=users["owner"])
    log_operation(other, users["owner"], "add")

    response = auth_client(role).get(f"/api/kits/{kit.pk}/operations/")
    assert response.status_code == 200
    assert response.data["count"] == 2
    assert [item["id"] for item in response.data["results"]] == [second.pk, first.pk]


def test_without_token(client, kit):
    response = client.get(f"/api/kits/{kit.pk}/operations/")
    assert response.status_code == 401


def test_outsider(auth_client, kit):
    response = auth_client("outsider").get(f"/api/kits/{kit.pk}/operations/")
    assert response.status_code == 404


def test_read_only(auth_client, kit, users):
    log_operation(kit, users["owner"], "add")
    client = auth_client("owner")
    url = f"/api/kits/{kit.pk}/operations/"
    assert client.post(url, {"type": "add"}).status_code == 405
    assert client.delete(url).status_code == 405
    assert Operation.objects.count() == 1
