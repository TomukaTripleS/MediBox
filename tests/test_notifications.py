from datetime import date, timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction

from medicines.models import Medicine, Package
from notifications.models import Notification
from notifications.services import run_checks

pytestmark = pytest.mark.django_db
TODAY = date(2027, 1, 1)


@pytest.fixture
def package(kit):
    medicine = Medicine.objects.create(kit=kit, name="Парацетамол", form="tablet", unit="pcs")
    return Package.objects.create(medicine=medicine, quantity=8, expires_on=TODAY + timedelta(days=5))


def test_notifications_for_owner_and_members(kit, users, package):
    kit.members.add(users["owner"], users["outsider"])
    assert run_checks(TODAY) == 3
    assert set(Notification.objects.values_list("recipient_id", flat=True)) == {
        user.pk for user in users.values()
    }
    notification = Notification.objects.get(recipient=users["owner"])
    assert notification.kind == "expiring"
    assert notification.event_key == "expires_7d:2027-01-06"
    assert notification.kit == kit
    assert notification.medicine == package.medicine
    assert "Парацетамол" in notification.message
    assert not notification.is_read


def test_no_duplicates(package):
    assert run_checks(TODAY) == 2
    assert run_checks(TODAY) == 0
    assert run_checks(TODAY + timedelta(days=1)) == 0
    assert Notification.objects.count() == 2


@pytest.mark.parametrize("days, kind", [(-1, "expired"), (0, "expiring"), (7, "expiring"), (8, None)])
def test_expiry_boundaries(package, days, kind):
    package.expires_on = TODAY + timedelta(days=days)
    package.save()
    assert run_checks(TODAY) == (2 if kind else 0)
    assert set(Notification.objects.values_list("kind", flat=True)) == ({kind} if kind else set())


def test_empty_package_is_ignored(package):
    package.quantity = 0
    package.save()
    assert run_checks(TODAY) == 0
    assert not Notification.objects.exists()


def test_expired_event_after_warning(package):
    assert run_checks(TODAY) == 2
    assert run_checks(TODAY + timedelta(days=6)) == 2
    assert run_checks(TODAY + timedelta(days=7)) == 0
    assert Notification.objects.filter(kind="expired").count() == 2


def test_changed_expiry_is_new_event(package):
    run_checks(TODAY)
    package.expires_on = TODAY + timedelta(days=6)
    package.save()
    assert run_checks(TODAY) == 2
    assert run_checks(TODAY) == 0


def test_removed_member_gets_no_new_notifications(kit, users, package):
    run_checks(TODAY)
    kit.members.remove(users["member"])
    assert run_checks(TODAY + timedelta(days=6)) == 1
    assert not Notification.objects.filter(recipient=users["member"], kind="expired").exists()


def test_database_rejects_duplicate(package):
    run_checks(TODAY)
    notification = Notification.objects.first()
    notification.pk = None
    with pytest.raises(IntegrityError), transaction.atomic():
        notification.save(force_insert=True)


def test_command(package, monkeypatch):
    monkeypatch.setattr("notifications.services.timezone.localdate", lambda: TODAY)
    output = StringIO()
    call_command("check_notifications", stdout=output)
    assert output.getvalue().strip() == "Створено сповіщень: 2"
    assert Notification.objects.count() == 2
