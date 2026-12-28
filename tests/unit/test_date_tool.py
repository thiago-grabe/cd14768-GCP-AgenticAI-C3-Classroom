"""Unit tests for the current-date tool."""

from __future__ import annotations

import datetime as dt


def test_returns_date_weekday_time_and_timezone(starter, monkeypatch):
    monkeypatch.setenv("STORE_TIMEZONE", "America/Los_Angeles")
    result = starter.date_tool.get_current_date()
    assert set(result) == {"date", "weekday", "time", "timezone"}
    assert result["timezone"] == "America/Los_Angeles"
    parsed = dt.date.fromisoformat(result["date"])
    assert result["weekday"] == parsed.strftime("%A")


def test_unknown_timezone_falls_back_to_store_default(starter, monkeypatch, caplog):
    monkeypatch.setenv("STORE_TIMEZONE", "Mars/Olympus_Mons")
    result = starter.date_tool.get_current_date()
    assert result["timezone"] == "America/Los_Angeles"
    assert "Unknown STORE_TIMEZONE" in caplog.text
