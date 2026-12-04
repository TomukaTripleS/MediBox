import pytest

from medicines.models import Medicine, Package
from operations.models import Operation

pytestmark = pytest.mark.django_db

DATA = {"name": "Ібупрофен", "form": "tablet", "unit": "pcs"}


@pytest.fixture
def medicine(kit):
    return Medicine.objects.create(kit=kit, name="Парацетамол", form="tablet", unit="pcs")


def test_create_is_logged(auth_client, users, kit):
    response = auth_client("member").post(f"/api/kits/{kit.id}/medicines/", DATA, format="json")
    assert response.status_code == 201
    operation = Operation.objects.get()
    assert (operation.type, operation.kit, operation.user) == ("add", kit, users["member"])
    assert (operation.medicine_id, operation.medicine_name) == (response.data["id"], "Ібупрофен")


def test_update_is_logged(auth_client, kit, medicine):
    url = f"/api/kits/{kit.id}/medicines/{medicine.id}/"
    assert auth_client("member").patch(url, {"name": "Нурофен"}, format="json").status_code == 200
    operation = Operation.objects.get()
    assert (operation.type, operation.medicine, operation.medicine_name) == ("edit", medicine, "Нурофен")


def test_delete_is_logged_and_kept(auth_client, kit, medicine):
    Package.objects.create(medicine=medicine, quantity=10, expires_on="2027-01-01")
    Package.objects.create(medicine=medicine, quantity=5, expires_on="2027-02-01")
    assert auth_client("owner").delete(f"/api/kits/{kit.id}/medicines/{medicine.id}/").status_code == 204
    operation = Operation.objects.get()
    assert (operation.type, operation.medicine, operation.medicine_name) == ("delete", None, "Парацетамол")
    assert operation.delta == -15
    history = auth_client("member").get(f"/api/kits/{kit.id}/operations/")
    assert [item["type"] for item in history.data["results"]] == ["delete"]


def test_rejected_requests_are_not_logged(auth_client, client, kit, medicine):
    url = f"/api/kits/{kit.id}/medicines/"
    duplicate = {"name": "парацетамол", "form": "tablet", "unit": "pcs"}
    assert auth_client("owner").post(url, {"name": ""}, format="json").status_code == 400
    assert auth_client("owner").post(url, duplicate, format="json").status_code == 400
    assert auth_client("member").delete(f"{url}{medicine.id}/").status_code == 403
    assert auth_client("outsider").post(url, DATA, format="json").status_code == 404
    assert client.post(url, DATA, format="json").status_code == 401
    assert not Operation.objects.exists()
