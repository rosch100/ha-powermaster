"""Shared fixtures: a fake PowerMaster+ API and the coordinator timer rule."""

from typing import Any

import pytest
from custom_components.powermaster.client import PowerMasterClient

from test_sensors import SAMPLE_DATA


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
