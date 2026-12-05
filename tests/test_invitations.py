import pytest

from kits.models import Invitation

pytestmark = pytest.mark.django_db


def invite(client, kit, username):
    return client.post(f"/api/kits/{kit.id}/invite/", {"username": username}, format="json")


def test_invite_and_accept(auth_client, users, kit):
    response = invite(auth_client("owner"), kit, "outsider")
    assert response.status_code == 201
    assert (response.data["user"], response.data["status"]) == (users["outsider"].id, "pending")
    outsider = auth_client("outsider")
    assert outsider.get(f"/api/kits/{kit.id}/").status_code == 404
    listed = outsider.get("/api/invitations/")
    assert [(item["kit"], item["kit_name"]) for item in listed.data] == [(kit.id, kit.name)]
    accepted = outsider.post(f"/api/invitations/{response.data['id']}/accept/")
    assert accepted.status_code == 200
    assert accepted.data["status"] == "accepted"
    assert outsider.get(f"/api/kits/{kit.id}/").status_code == 200
    assert set(kit.members.all()) == {users["member"], users["outsider"]}


def test_decline(auth_client, kit):
    invitation_id = invite(auth_client("owner"), kit, "outsider").data["id"]
    response = auth_client("outsider").post(f"/api/invitations/{invitation_id}/decline/")
    assert response.status_code == 200
    assert response.data["status"] == "declined"
    assert auth_client("outsider").get(f"/api/kits/{kit.id}/").status_code == 404


@pytest.mark.parametrize("username", ["owner", "member", "nobody", ""])
def test_invalid_invite(auth_client, kit, username):
    assert invite(auth_client("owner"), kit, username).status_code == 400
    assert Invitation.objects.count() == 0


def test_repeat_invite(auth_client, kit):
    client = auth_client("owner")
    first = invite(client, kit, "outsider").data["id"]
    assert invite(client, kit, "outsider").status_code == 400
    auth_client("outsider").post(f"/api/invitations/{first}/decline/")
    assert invite(client, kit, "outsider").status_code == 201


def test_only_owner_can_invite(auth_client, client, kit):
    assert invite(auth_client("member"), kit, "outsider").status_code == 403
    assert invite(auth_client("outsider"), kit, "outsider").status_code == 404
    assert invite(client, kit, "outsider").status_code == 401
    assert Invitation.objects.count() == 0


def test_retrieve_own_invitation(auth_client, kit):
    invitation_id = invite(auth_client("owner"), kit, "outsider").data["id"]
    response = auth_client("outsider").get(f"/api/invitations/{invitation_id}/")
    assert response.status_code == 200
    assert response.data["kit_name"] == kit.name


def test_only_invited_user_can_see_and_answer(auth_client, client, kit):
    invitation_id = invite(auth_client("owner"), kit, "outsider").data["id"]
    url = f"/api/invitations/{invitation_id}/"
    for role in ["owner", "member"]:
        other = auth_client(role)
        assert other.get("/api/invitations/").data == []
        assert other.get(url).status_code == 404
        assert other.post(f"{url}accept/").status_code == 404
        assert other.post(f"{url}decline/").status_code == 404
    assert client.get("/api/invitations/").status_code == 401
    assert client.get(url).status_code == 401
    assert client.post(f"{url}accept/").status_code == 401
    assert client.post(f"{url}decline/").status_code == 401
    assert Invitation.objects.get().status == "pending"


@pytest.mark.parametrize("first,second,status", [
    ("accept", "accept", "accepted"),
    ("accept", "decline", "accepted"),
    ("decline", "accept", "declined"),
    ("decline", "decline", "declined"),
])
def test_cannot_answer_twice(auth_client, users, kit, first, second, status):
    invitation_id = invite(auth_client("owner"), kit, "outsider").data["id"]
    outsider = auth_client("outsider")
    outsider.post(f"/api/invitations/{invitation_id}/{first}/")
    assert outsider.post(f"/api/invitations/{invitation_id}/{second}/").status_code == 400
    assert Invitation.objects.get().status == status
    assert (users["outsider"] in kit.members.all()) == (status == "accepted")


def test_invitations_deleted_with_kit(auth_client, kit):
    invite(auth_client("owner"), kit, "outsider")
    auth_client("owner").delete(f"/api/kits/{kit.id}/")
    assert not Invitation.objects.exists()


def test_invite_by_id(auth_client, users, kit):
    url = f"/api/kits/{kit.id}/invite/"
    response = auth_client("owner").post(url, {"user_id": users["outsider"].id}, format="json")
    assert response.status_code == 201
    assert Invitation.objects.get().user == users["outsider"]


@pytest.mark.parametrize("body", [{"user_id": 999}, {"user_id": "abc"}, {}, {"user_id": 1, "username": "outsider"}])
def test_invalid_invite_by_id(auth_client, kit, body):
    assert auth_client("owner").post(f"/api/kits/{kit.id}/invite/", body, format="json").status_code == 400
    assert Invitation.objects.count() == 0


@pytest.mark.parametrize("role", ["owner", "member"])
def test_invite_by_id_with_access(auth_client, users, kit, role):
    url = f"/api/kits/{kit.id}/invite/"
    assert auth_client("owner").post(url, {"user_id": users[role].id}, format="json").status_code == 400
