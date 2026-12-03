import pytest

from medicines.models import Medicine
from notifications.models import Notification

pytestmark = pytest.mark.django_db


@pytest.fixture
def notification(kit, users):
    medicine = Medicine.objects.create(kit=kit, name="Ібупрофен", form="tablet", unit="pcs")
    return Notification.objects.create(
        recipient=users["member"], kit=kit, medicine=medicine,
        kind="low_stock", event_key="low_stock:2027-01-01", message="Малий залишок",
    )


def test_list_only_own(auth_client, users, notification):
    other = Notification.objects.create(
        recipient=users["owner"], kit=notification.kit, medicine=notification.medicine,
        kind="low_stock", event_key="low_stock:2027-01-01", message="Малий залишок",
    )
    response = auth_client("member").get("/api/notifications/")
    assert response.status_code == 200
    assert response.data["count"] == 1
    assert response.data["results"][0]["id"] == notification.pk
    assert response.data["results"][0]["package"] is None
    response = auth_client("owner").get("/api/notifications/")
    assert response.data["results"][0]["id"] == other.pk


def test_list_requires_token(client):
    assert client.get("/api/notifications/").status_code == 401


def test_empty_list(auth_client, notification):
    response = auth_client("outsider").get("/api/notifications/")
    assert response.status_code == 200
    assert response.data["count"] == 0


def test_pagination_and_order(auth_client, notification):
    for number in range(20):
        Notification.objects.create(
            recipient=notification.recipient, kit=notification.kit, medicine=notification.medicine,
            kind="low_stock", event_key=f"event:{number}", message="Малий залишок",
        )
    client = auth_client("member")
    first = client.get("/api/notifications/")
    assert first.data["count"] == 21
    assert len(first.data["results"]) == 20
    assert first.data["next"] is not None
    second = client.get("/api/notifications/?page=2")
    assert [item["id"] for item in second.data["results"]] == [notification.pk]
    assert second.data["next"] is None


def test_cannot_create_or_delete(auth_client, notification):
    client = auth_client("member")
    assert client.post("/api/notifications/", {"message": "Текст"}).status_code == 405
    assert client.delete("/api/notifications/").status_code == 405
    assert Notification.objects.count() == 1


def test_mark_read(auth_client, notification):
    client = auth_client("member")
    url = f"/api/notifications/{notification.pk}/read/"
    response = client.post(url, {"message": "Інший текст", "is_read": False}, format="json")
    assert response.status_code == 200
    assert response.data["is_read"] is True
    notification.refresh_from_db()
    assert notification.is_read
    assert notification.message == "Малий залишок"
    assert client.post(url).status_code == 200
    assert Notification.objects.count() == 1


def test_cannot_read_someone_elses_notification(auth_client, notification):
    response = auth_client("owner").post(f"/api/notifications/{notification.pk}/read/")
    assert response.status_code == 404
    notification.refresh_from_db()
    assert not notification.is_read


def test_read_requires_token(client, notification):
    response = client.post(f"/api/notifications/{notification.pk}/read/")
    assert response.status_code == 401
    notification.refresh_from_db()
    assert not notification.is_read


def test_missing_notification(auth_client, notification):
    response = auth_client("member").post(f"/api/notifications/{notification.pk + 1}/read/")
    assert response.status_code == 404


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_no_edit_or_delete_endpoint(auth_client, notification, method):
    client = auth_client("member")
    response = getattr(client, method)(f"/api/notifications/{notification.pk}/read/")
    assert response.status_code == 405
    notification.refresh_from_db()
    assert not notification.is_read
