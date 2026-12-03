import pytest

from kits.models import Kit
from medicines.models import Medicine, Package, Usage
from medicines.serializers import PackageSerializer

pytestmark = pytest.mark.django_db


@pytest.fixture
def package(kit):
    medicine = Medicine.objects.create(kit=kit, name="Парацетамол", form="tablet", unit="pcs")
    return Package.objects.create(medicine=medicine, quantity=10, expires_on="2027-05-01")


def use(client, package, amount):
    url = f"/api/kits/{package.medicine.kit_id}/packages/{package.id}/use/"
    return client.post(url, {"amount": amount}, format="json")


@pytest.mark.parametrize("role", ["owner", "member"])
def test_use_decreases_quantity_and_saves_history(auth_client, users, package, role):
    response = use(auth_client(role), package, 3)
    assert response.status_code == 200
    assert response.data["quantity"] == 7
    usage = Usage.objects.get()
    assert (usage.package, usage.user, usage.amount) == (package, users[role], 3)


def test_use_all_left(auth_client, package):
    response = use(auth_client("owner"), package, 10)
    assert response.status_code == 200
    assert response.data["quantity"] == 0


@pytest.mark.parametrize("amount", [11, 0, -5, "багато"])
def test_wrong_amount_changes_nothing(auth_client, package, amount):
    response = use(auth_client("owner"), package, amount)
    assert response.status_code == 400
    package.refresh_from_db()
    assert package.quantity == 10
    assert Usage.objects.count() == 0


def test_outsider_and_anonymous_cannot_use(auth_client, client, package):
    assert use(auth_client("outsider"), package, 1).status_code == 404
    assert use(client, package, 1).status_code == 401
    package.refresh_from_db()
    assert package.quantity == 10


def test_history_shows_only_this_kit(auth_client, users, kit, package):
    use(auth_client("member"), package, 2)
    use(auth_client("owner"), package, 1)
    other = Kit.objects.create(name="Чужа", owner=users["outsider"])
    foreign = Medicine.objects.create(kit=other, name="Аспірин", form="tablet", unit="pcs")
    use(auth_client("outsider"), Package.objects.create(medicine=foreign, quantity=5, expires_on="2027-01-01"), 1)
    response = auth_client("member").get(f"/api/kits/{kit.id}/usages/")
    assert response.status_code == 200
    assert [(item["amount"], item["user"], item["medicine"]) for item in response.data] == [
        (1, users["owner"].id, "Парацетамол"),
        (2, users["member"].id, "Парацетамол"),
    ]


def test_history_is_read_only(auth_client, kit, package):
    response = auth_client("owner").post(f"/api/kits/{kit.id}/usages/", {"package": package.id, "amount": 1}, format="json")
    assert response.status_code == 405


def test_patch_does_not_overwrite_quantity(kit, package):
    stale = Package.objects.get(pk=package.pk)
    Package.objects.filter(pk=package.pk).update(quantity=4)
    serializer = PackageSerializer(stale, data={"expires_on": "2028-01-01"}, partial=True, context={"kit": kit})
    assert serializer.is_valid()
    serializer.save()
    package.refresh_from_db()
    assert (package.quantity, str(package.expires_on)) == (4, "2028-01-01")
