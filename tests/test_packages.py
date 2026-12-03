from datetime import date

import pytest
from django.core.exceptions import ValidationError

from kits.models import Kit
from medicines.models import Medicine, Package
from operations.models import Operation

pytestmark = pytest.mark.django_db

DATA = {"quantity": 10, "expires_on": "2027-06-01"}


@pytest.fixture
def medicine(kit):
    return Medicine.objects.create(kit=kit, name="Парацетамол", form="tablet", unit="pcs")


@pytest.fixture
def package(medicine):
    return Package.objects.create(medicine=medicine, quantity=8, expires_on=date(2027, 1, 1))


def packages_url(kit, medicine):
    return f"/api/kits/{kit.id}/medicines/{medicine.id}/packages/"


def detail_url(kit, medicine, package):
    return f"{packages_url(kit, medicine)}{package.id}/"


@pytest.mark.parametrize("role", ["owner", "member"])
def test_create(auth_client, kit, medicine, role):
    response = auth_client(role).post(packages_url(kit, medicine), DATA, format="json")
    assert response.status_code == 201
    assert response.data == {"id": response.data["id"], **DATA}
    assert Package.objects.get().medicine == medicine


@pytest.mark.parametrize("data", [
    {},
    {**DATA, "quantity": 0},
    {**DATA, "quantity": -1},
    {**DATA, "expires_on": "01.06.2027"},
    {**DATA, "expires_on": "2027-02-30"},
])
def test_invalid_create(auth_client, kit, medicine, data):
    response = auth_client("owner").post(packages_url(kit, medicine), data, format="json")
    assert response.status_code == 400
    assert Package.objects.count() == 0


def test_list_shows_only_this_medicine_sorted(auth_client, kit, medicine, package):
    later = Package.objects.create(medicine=medicine, quantity=3, expires_on=date(2028, 1, 1))
    earlier = Package.objects.create(medicine=medicine, quantity=5, expires_on=date(2026, 12, 31))
    other = Medicine.objects.create(kit=kit, name="Ібупрофен", form="tablet", unit="pcs")
    Package.objects.create(medicine=other, quantity=1, expires_on=date(2026, 1, 1))
    response = auth_client("member").get(packages_url(kit, medicine))
    assert response.status_code == 200
    assert [item["id"] for item in response.data] == [earlier.id, package.id, later.id]


@pytest.mark.parametrize("role", ["owner", "member"])
def test_retrieve_and_update(auth_client, kit, medicine, package, role):
    client = auth_client(role)
    detail = detail_url(kit, medicine, package)
    assert client.get(detail).data == {"id": package.id, "quantity": 8, "expires_on": "2027-01-01"}
    assert client.put(detail, DATA, format="json").status_code == 200
    assert client.patch(detail, {"quantity": 0}, format="json").status_code == 200
    package.refresh_from_db()
    assert (package.quantity, package.expires_on) == (0, date(2027, 6, 1))


def test_negative_update_is_rejected(auth_client, kit, medicine, package):
    response = auth_client("owner").patch(detail_url(kit, medicine, package), {"quantity": -1}, format="json")
    assert response.status_code == 400
    package.refresh_from_db()
    assert package.quantity == 8


def test_owner_can_delete(auth_client, kit, medicine, package):
    response = auth_client("owner").delete(detail_url(kit, medicine, package))
    assert response.status_code == 204
    assert Package.objects.count() == 0


def test_member_cannot_delete(auth_client, kit, medicine, package):
    response = auth_client("member").delete(detail_url(kit, medicine, package))
    assert response.status_code == 403
    assert Package.objects.get() == package
    assert not Operation.objects.exists()


def test_outsider_gets_404(auth_client, kit, medicine, package):
    client = auth_client("outsider")
    detail = detail_url(kit, medicine, package)
    assert client.get(packages_url(kit, medicine)).status_code == 404
    assert client.post(packages_url(kit, medicine), DATA, format="json").status_code == 404
    assert client.get(detail).status_code == 404
    assert client.patch(detail, {"quantity": 1}, format="json").status_code == 404
    assert client.delete(detail).status_code == 404
    package.refresh_from_db()
    assert package.quantity == 8
    assert not Operation.objects.exists()


def test_medicine_from_other_kit_is_404(auth_client, users, kit):
    other = Kit.objects.create(name="Дача", owner=users["owner"])
    foreign = Medicine.objects.create(kit=other, name="Ібупрофен", form="tablet", unit="pcs")
    client = auth_client("owner")
    assert client.get(packages_url(kit, foreign)).status_code == 404
    assert client.post(packages_url(kit, foreign), DATA, format="json").status_code == 404
    assert Package.objects.count() == 0


def test_package_of_other_medicine_is_404(auth_client, kit, medicine, package):
    other = Medicine.objects.create(kit=kit, name="Ібупрофен", form="tablet", unit="pcs")
    client = auth_client("owner")
    detail = detail_url(kit, other, package)
    assert client.get(detail).status_code == 404
    assert client.patch(detail, {"quantity": 1}, format="json").status_code == 404
    assert client.delete(detail).status_code == 404
    assert Package.objects.get() == package


def test_requires_token(client, kit, medicine):
    assert client.get(packages_url(kit, medicine)).status_code == 401
    assert client.post(packages_url(kit, medicine), DATA, format="json").status_code == 401


def test_create_is_logged(auth_client, users, kit, medicine):
    response = auth_client("member").post(packages_url(kit, medicine), DATA, format="json")
    operation = Operation.objects.get()
    assert operation.type == "add"
    assert operation.package_id == response.data["id"]
    assert operation.user == users["member"]
    assert (operation.delta, operation.quantity_after) == (10, 10)


def test_update_is_logged(auth_client, kit, medicine, package):
    auth_client("member").patch(detail_url(kit, medicine, package), {"quantity": 3}, format="json")
    operation = Operation.objects.get()
    assert operation.type == "edit"
    assert operation.package == package
    assert (operation.delta, operation.quantity_after) == (-5, 3)


def test_delete_is_logged(auth_client, kit, medicine, package):
    auth_client("owner").delete(detail_url(kit, medicine, package))
    operation = Operation.objects.get()
    assert operation.type == "delete"
    assert operation.medicine == medicine
    assert operation.package is None
    assert operation.delta == -8
    assert operation.medicine_name == "Парацетамол"
    assert "2027-01-01" in operation.comment


def test_create_is_atomic(auth_client, kit, medicine, monkeypatch):
    def fail(*args, **kwargs):
        raise ValidationError("fail")

    monkeypatch.setattr("medicines.views.log_operation", fail)
    with pytest.raises(ValidationError):
        auth_client("owner").post(packages_url(kit, medicine), DATA, format="json")
    assert Package.objects.count() == 0
