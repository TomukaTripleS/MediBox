from datetime import datetime
from io import StringIO
from unittest.mock import Mock
from zoneinfo import ZoneInfo

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError

from notifications.management.commands import run_notification_scheduler as scheduler


@pytest.fixture(autouse=True)
def mock_connections(monkeypatch):
    monkeypatch.setattr(scheduler, "close_old_connections", Mock())


def test_daily_schedule(monkeypatch):
    clock = Mock(side_effect=[
        datetime(2027, 1, 1, 8, 59, tzinfo=ZoneInfo("Europe/Kyiv")),
        datetime(2027, 1, 1, 9, 0, tzinfo=ZoneInfo("Europe/Kyiv")),
        datetime(2027, 1, 1, 10, 0, tzinfo=ZoneInfo("Europe/Kyiv")),
        datetime(2027, 1, 2, 9, 0, tzinfo=ZoneInfo("Europe/Kyiv")),
        KeyboardInterrupt,
    ])
    check = Mock(return_value=2)
    monkeypatch.setattr(scheduler.timezone, "localtime", clock)
    monkeypatch.setattr(scheduler, "run_checks", check)
    monkeypatch.setattr(scheduler, "sleep", lambda seconds: None)
    call_command("run_notification_scheduler", stdout=StringIO())
    assert check.call_count == 2
    assert check.call_args_list[0].kwargs["today"] == datetime(2027, 1, 1).date()
    assert check.call_args_list[1].kwargs["today"] == datetime(2027, 1, 2).date()


def test_late_start_runs_immediately(monkeypatch):
    now = datetime(2027, 1, 1, 15, 0, tzinfo=ZoneInfo("Europe/Kyiv"))
    check = Mock(return_value=3)
    monkeypatch.setattr(scheduler.timezone, "localtime", lambda: now)
    monkeypatch.setattr(scheduler, "run_checks", check)
    monkeypatch.setattr(scheduler, "sleep", Mock(side_effect=KeyboardInterrupt))
    output = StringIO()
    call_command("run_notification_scheduler", hour=14, minute=30, stdout=output)
    check.assert_called_once_with(today=now.date())
    assert "2027-01-01: створено сповіщень: 3" in output.getvalue()


def test_database_error_is_retried(monkeypatch):
    now = datetime(2027, 1, 1, 10, 0, tzinfo=ZoneInfo("Europe/Kyiv"))
    check = Mock(side_effect=[DatabaseError("Недоступна БД"), 2])
    monkeypatch.setattr(scheduler.timezone, "localtime", Mock(side_effect=[now, now, KeyboardInterrupt]))
    monkeypatch.setattr(scheduler, "run_checks", check)
    monkeypatch.setattr(scheduler, "sleep", lambda seconds: None)
    output, errors = StringIO(), StringIO()
    call_command("run_notification_scheduler", stdout=output, stderr=errors)
    assert check.call_count == 2
    assert "повтор через хвилину" in errors.getvalue()
    assert "створено сповіщень: 2" in output.getvalue()


@pytest.mark.parametrize("option, value", [("--hour", "24"), ("--minute", "60")])
def test_invalid_time(option, value):
    with pytest.raises(CommandError):
        call_command("run_notification_scheduler", option, value)
