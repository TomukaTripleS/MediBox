import pytest
from django.contrib.auth import get_user_model

pytestmark = pytest.mark.django_db

URL = "/api/auth/register/"


def test_register_and_login(client):
    data = {"username": "nikita", "password": "strong-pass-1"}
    response = client.post(URL, data, format="json")
    assert response.status_code == 201
    assert response.data == {"id": response.data["id"], "username": "nikita"}
    token = client.post("/api/token/", data, format="json")
    assert token.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.data['access']}")
    assert client.get("/api/kits/").status_code == 200


def test_password_is_hashed(client):
    client.post(URL, {"username": "nikita", "password": "strong-pass-1"}, format="json")
    user = get_user_model().objects.get(username="nikita")
    assert user.password != "strong-pass-1"
    assert user.check_password("strong-pass-1")


@pytest.mark.parametrize("data", [
    {},
    {"username": "nikita"},
    {"username": "nikita", "password": ""},
    {"username": "nikita", "password": "short"},
    {"username": "nikita", "password": "12345678"},
    {"username": "nikita", "password": "password"},
    {"username": "nikita", "password": "nikita2026"},
    {"username": "", "password": "strong-pass-1"},
    {"username": "bad name!", "password": "strong-pass-1"},
])
def test_invalid_register(client, data):
    response = client.post(URL, data, format="json")
    assert response.status_code == 400
    assert not get_user_model().objects.exists()


@pytest.mark.parametrize("username", ["owner", "ｏｗｎｅｒ"])
def test_username_taken(client, users, username):
    response = client.post(URL, {"username": username, "password": "strong-pass-1"}, format="json")
    assert response.status_code == 400
    assert get_user_model().objects.filter(username="owner").count() == 1


def test_register_ignores_bad_token(client):
    client.credentials(HTTP_AUTHORIZATION="Bearer invalid")
    response = client.post(URL, {"username": "nikita", "password": "strong-pass-1"}, format="json")
    assert response.status_code == 201
