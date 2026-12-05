import logging
from datetime import timedelta
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from django.core.cache import cache
from django.utils import timezone
from pydantic import ValidationError

from assistant import services
from assistant.services import Advice, Match
from medicines.models import Medicine, Package

URL = "/api/kits/{}/assistant/"


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    cache.clear()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")


@pytest.fixture
def medicines(kit):
    today = timezone.localdate()
    ibuprofen = Medicine.objects.create(kit=kit, name="Ібупрофен", form="tablet", unit="pcs")
    Package.objects.create(medicine=ibuprofen, quantity=10, expires_on=today + timedelta(days=90))
    expired = Medicine.objects.create(kit=kit, name="Старий сироп", form="syrup", unit="ml")
    Package.objects.create(medicine=expired, quantity=100, expires_on=today - timedelta(days=1))
    empty = Medicine.objects.create(kit=kit, name="Порожній спрей", form="spray", unit="pcs")
    Package.objects.create(medicine=empty, quantity=0, expires_on=today + timedelta(days=90))
    return {"ibuprofen": ibuprofen, "expired": expired, "empty": empty}


class FakeClient:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []
        self.messages = self

    def __call__(self, **kwargs):
        return self

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


def advice(*ids, urgent=False):
    return Advice(
        matches=[Match(medicine_id=i, reason="знеболює", cautions="не натщесерце") for i in ids],
        ask_pharmacist=["засіб від нежитю"],
        see_doctor=urgent,
        urgent=urgent,
        red_flags=["задишка"] if urgent else [],
        summary="Можна спробувати ібупрофен.",
    )


def use(monkeypatch, client):
    monkeypatch.setattr(services.anthropic, "Anthropic", client)
    return client


def test_member_gets_matches_from_own_kit(auth_client, kit, medicines, monkeypatch):
    fake = use(monkeypatch, FakeClient(SimpleNamespace(stop_reason="end_turn", parsed_output=advice(medicines["ibuprofen"].id))))
    response = auth_client("member").post(URL.format(kit.pk), {"symptoms": "болить голова"}, format="json")
    assert response.status_code == 200
    assert response.data["matches"] == [
        {"medicine_id": medicines["ibuprofen"].id, "name": "Ібупрофен", "reason": "знеболює", "cautions": "не натщесерце"}
    ]
    assert response.data["disclaimer"]
    call = fake.calls[0]
    assert call["model"] == "claude-haiku-5-5"
    assert call["output_config"] == {"effort": "high"}


def test_prompt_lists_only_usable_medicines(auth_client, kit, medicines, monkeypatch):
    fake = use(monkeypatch, FakeClient(SimpleNamespace(stop_reason="end_turn", parsed_output=advice())))
    auth_client("owner").post(URL.format(kit.pk), {"symptoms": "кашель", "for_child": True}, format="json")
    prompt = fake.calls[0]["messages"][0]["content"]
    assert f"{medicines['ibuprofen'].id}: Ібупрофен (Таблетки, залишок 10 шт)" in prompt
    assert "Старий сироп" not in prompt
    assert "Порожній спрей" not in prompt
    assert "Для кого: дитина" in prompt


def test_unknown_and_unusable_ids_are_dropped(auth_client, kit, medicines, monkeypatch):
    answer = advice(medicines["ibuprofen"].id, medicines["expired"].id, 9999)
    use(monkeypatch, FakeClient(SimpleNamespace(stop_reason="end_turn", parsed_output=answer)))
    response = auth_client("owner").post(URL.format(kit.pk), {"symptoms": "болить голова"}, format="json")
    assert [m["medicine_id"] for m in response.data["matches"]] == [medicines["ibuprofen"].id]


def test_urgent_flags_are_returned(auth_client, kit, medicines, monkeypatch):
    use(monkeypatch, FakeClient(SimpleNamespace(stop_reason="end_turn", parsed_output=advice(urgent=True))))
    response = auth_client("owner").post(URL.format(kit.pk), {"symptoms": "важко дихати"}, format="json")
    assert response.data["urgent"] is True
    assert response.data["red_flags"] == ["задишка"]


@pytest.mark.parametrize("stop_reason, parsed", [("refusal", None), ("max_tokens", None), ("end_turn", None)])
def test_unusable_answer_gives_503(auth_client, kit, medicines, monkeypatch, stop_reason, parsed):
    use(monkeypatch, FakeClient(SimpleNamespace(stop_reason=stop_reason, parsed_output=parsed)))
    response = auth_client("owner").post(URL.format(kit.pk), {"symptoms": "болить голова"}, format="json")
    assert response.status_code == 503
    assert response.data["detail"]


def test_timeout_gives_503(auth_client, kit, medicines, monkeypatch):
    error = anthropic.APITimeoutError(request=httpx2.Request("POST", "https://api.anthropic.com"))
    use(monkeypatch, FakeClient(error=error))
    response = auth_client("owner").post(URL.format(kit.pk), {"symptoms": "болить голова"}, format="json")
    assert response.status_code == 503


def test_broken_json_gives_503(auth_client, kit, medicines, monkeypatch):
    with pytest.raises(ValidationError) as broken:
        Advice.model_validate_json('{"matches": [')
    use(monkeypatch, FakeClient(error=broken.value))
    response = auth_client("owner").post(URL.format(kit.pk), {"symptoms": "болить голова"}, format="json")
    assert response.status_code == 503


def test_missing_key_gives_503(auth_client, kit, medicines, monkeypatch):
    fake = use(monkeypatch, FakeClient())
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    response = auth_client("owner").post(URL.format(kit.pk), {"symptoms": "болить голова"}, format="json")
    assert response.status_code == 503
    assert fake.calls == []


def test_symptoms_are_not_logged(auth_client, kit, medicines, monkeypatch, caplog):
    use(monkeypatch, FakeClient(SimpleNamespace(stop_reason="end_turn", parsed_output=advice())))
    with caplog.at_level(logging.DEBUG):
        auth_client("owner").post(URL.format(kit.pk), {"symptoms": "секретна скарга"}, format="json")
    assert "секретна скарга" not in caplog.text


def test_anonymous_gets_401(client, kit):
    assert client.post(URL.format(kit.pk), {"symptoms": "болить"}, format="json").status_code == 401


def test_outsider_gets_404(auth_client, kit):
    assert auth_client("outsider").post(URL.format(kit.pk), {"symptoms": "болить"}, format="json").status_code == 404


@pytest.mark.parametrize("body", [{}, {"symptoms": ""}, {"symptoms": "а" * 501}])
def test_invalid_request_gives_400(auth_client, kit, body):
    assert auth_client("owner").post(URL.format(kit.pk), body, format="json").status_code == 400


def test_requests_are_throttled(auth_client, kit, medicines, monkeypatch):
    use(monkeypatch, FakeClient(SimpleNamespace(stop_reason="end_turn", parsed_output=advice())))
    owner = auth_client("owner")
    codes = [owner.post(URL.format(kit.pk), {"symptoms": "болить"}, format="json").status_code for _ in range(11)]
    assert codes[:10] == [200] * 10
    assert codes[10] == 429


def test_schema_has_assistant(client):
    assert "/api/kits/{kit_pk}/assistant/" in client.get("/api/schema/?format=json").json()["paths"]
