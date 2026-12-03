import pytest

from kits.models import Kit
from medicines.models import Medicine, Package

pytestmark = pytest.mark.django_db


@pytest.fixture
def medicine(kit):
    return Medicine.objects.create(kit=kit, name="Парацетамол", form="tablet", unit="pcs")


@pytest.fixture
def package(medicine):
    return Package.objects.create(medicine=medicine, quantity=20, expires_on="2027-05-01")


@pytest.mark.parametrize("role", ["owner", "member"])
def test_create_package(auth_client, kit, medicine, role):
    data = {"medicine": medicine.id, "quantity": 10, "expires_on": "2027-01-31"}
    response = auth_client(role).post(f"/api/kits/{kit.id}/packages/", data, format="json")
    assert response.status_code == 201
    assert response.data == {"id": response.data["id"], **data}


@pytest.mark.parametrize("data", [
    {},
    {"quantity": -1, "expires_on": "2027-01-31"},
    {"quantity": 10, "expires_on": "завтра"},
    {"quantity": 10},
])
def test_invalid_package(auth_client, kit, medicine, data):
    response = auth_client("owner").post(f"/api/kits/{kit.id}/packages/", {"medicine": medicine.id, **data}, format="json")
    assert response.status_code == 400
    assert Package.objects.count() == 0


def test_medicine_from_other_kit_is_rejected(auth_client, users, kit):
    other = Kit.objects.create(name="Чужа", owner=users["outsider"])
    foreign = Medicine.objects.create(kit=other, name="Аспірин", form="tablet", unit="pcs")
    data = {"medicine": foreign.id, "quantity": 5, "expires_on": "2027-01-31"}
    response = auth_client("owner").post(f"/api/kits/{kit.id}/packages/", data, format="json")
    assert response.status_code == 400
    assert Package.objects.count() == 0


def test_list_sorted_by_expiry(auth_client, kit, medicine, package):
    soon = Package.objects.create(medicine=medicine, quantity=5, expires_on="2026-12-31")
    response = auth_client("member").get(f"/api/kits/{kit.id}/packages/")
    assert [item["id"] for item in response.data] == [soon.id, package.id]


def test_member_can_update(auth_client, kit, package):
    response = auth_client("member").patch(f"/api/kits/{kit.id}/packages/{package.id}/", {"quantity": 15}, format="json")
    assert response.status_code == 200
    package.refresh_from_db()
    assert package.quantity == 15


def test_only_owner_can_delete(auth_client, kit, package):
    detail = f"/api/kits/{kit.id}/packages/{package.id}/"
    assert auth_client("member").delete(detail).status_code == 403
    assert Package.objects.count() == 1
    assert auth_client("owner").delete(detail).status_code == 204
    assert Package.objects.count() == 0


def test_outsider_and_anonymous(auth_client, client, kit, package):
    assert auth_client("outsider").get(f"/api/kits/{kit.id}/packages/{package.id}/").status_code == 404
    assert client.get(f"/api/kits/{kit.id}/packages/").status_code == 401
