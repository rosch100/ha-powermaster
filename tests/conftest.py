"""Shared fixtures: a fake PowerMaster+ API and the coordinator timer rule."""

import copy
from typing import Any

import pytest
from custom_components.powermaster.client import PowerMasterClient
from custom_components.powermaster.shutdown_settings import ShutdownValues

from test_sensors import SAMPLE_DATA
from test_shutdown import _data


@pytest.fixture
def expected_lingering_timers() -> bool:
    """Set-up entries keep their 60 s coordinator refresh timer; that is expected."""
    return True


@pytest.fixture
def fake_api(monkeypatch: pytest.MonkeyPatch) -> None:
    """Login succeeds and every endpoint returns SAMPLE_DATA."""

    async def _validate(self: PowerMasterClient) -> None:
        return None

    async def _get_data(self: PowerMasterClient) -> dict[str, Any]:
        return SAMPLE_DATA

    monkeypatch.setattr(PowerMasterClient, "async_validate", _validate)
    monkeypatch.setattr(PowerMasterClient, "get_data", _get_data)


@pytest.fixture
def device(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A fake device: it returns its data and stores the shutdown settings it is sent."""
    data = _data()
    applied: list[ShutdownValues] = []

    async def _get_data(self: PowerMasterClient) -> dict[str, Any]:
        return copy.deepcopy(data)

    async def _validate(self: PowerMasterClient) -> None:
        return None

    async def _apply(self: PowerMasterClient, values: ShutdownValues) -> None:
        applied.append(values)
        data["shutdown"] = {
            **data["shutdown"],
            "necessaryShutdownTime": values.shutdown_time_seconds,
            "shutdownUps": values.turn_off_ups,
        }

    monkeypatch.setattr(PowerMasterClient, "get_data", _get_data)
    monkeypatch.setattr(PowerMasterClient, "async_validate", _validate)
    monkeypatch.setattr(PowerMasterClient, "async_apply_shutdown_settings", _apply)
    return {"data": data, "writes": applied}


@pytest.fixture
def device_data(device: dict[str, Any]) -> dict[str, Any]:
    """Data that the device returns: a battery with an estimated reserve."""
    return device["data"]


@pytest.fixture
def writes(device: dict[str, Any]) -> list[ShutdownValues]:
    """Record the shutdown values that are sent to the device."""
    return device["writes"]
