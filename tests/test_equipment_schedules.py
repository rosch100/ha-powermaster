"""Connected Equipment and Scheduled Shutdown parsing and switches."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from typing import Any
from unittest.mock import MagicMock

import pytest
from custom_components.powermaster.client import PowerMasterClient
from custom_components.powermaster.const import DOMAIN
from custom_components.powermaster.equipment import (
    equipment_names_summary,
    named_equipment,
    shutdown_protected_equipment,
)
from custom_components.powermaster.schedules import (
    active_schedules,
    next_shutdown_datetime,
    schedules_summary,
)
from custom_components.powermaster.switch import ScheduleActiveSwitch
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from pytest_homeassistant.common import MockConfigEntry

from test_sensors import SAMPLE_DATA
from test_shutdown_integration import ENTRY_DATA


def test_named_equipment_skips_empty_outlets() -> None:
    named = named_equipment(SAMPLE_DATA)
    assert len(named) == 1
    assert named[0]["name"] == "HyperV"
    assert len(shutdown_protected_equipment(SAMPLE_DATA)) == 1
    assert equipment_names_summary(SAMPLE_DATA) == "HyperV"


def test_next_shutdown_picks_the_earliest_active_future() -> None:
    now = datetime.now(tz=timezone.utc)
    soon = now + timedelta(hours=2)
    later = now + timedelta(days=1)
    past = now - timedelta(hours=1)
    data = {
        "schedules": [
            {
                "id": 1,
                "type": 0,
                "active": True,
                "offTime": int(later.timestamp() * 1000),
                "onTime": 0,
                "onActive": False,
                "description": "",
                "bankPresentName": "ALL",
            },
            {
                "id": 2,
                "type": 1,
                "active": True,
                "offTime": int(soon.timestamp() * 1000),
                "onTime": 0,
                "onActive": False,
                "description": "nightly",
                "bankPresentName": "ALL",
            },
            {
                "id": 3,
                "type": 0,
                "active": False,
                "offTime": int(soon.timestamp() * 1000),
                "onTime": 0,
                "onActive": False,
                "description": "",
                "bankPresentName": "ALL",
            },
            {
                "id": 4,
                "type": 0,
                "active": True,
                "offTime": int(past.timestamp() * 1000),
                "onTime": 0,
                "onActive": False,
                "description": "",
                "bankPresentName": "ALL",
            },
        ]
    }
    assert len(active_schedules(data)) == 3
    nxt = next_shutdown_datetime(data)
    assert nxt is not None
    assert abs((nxt - soon).total_seconds()) < 2
    assert "Daily" in (schedules_summary(data) or "")


async def test_schedule_active_switch_is_created_and_writes(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(tz=timezone.utc)
    data = copy.deepcopy(SAMPLE_DATA)
    data["status"]["battery"]["stateText"] = "Normal"
    data["schedules"] = [
        {
            "id": 7,
            "type": 0,
            "active": True,
            "offTime": int((now + timedelta(days=1)).timestamp() * 1000),
            "onTime": 0,
            "onActive": False,
            "description": "maintenance",
            "bankPresentName": "ALL",
            "name": "",
            "bankId": 0,
            "outletId": 0,
            "used": False,
            "expectOffTime": 0,
            "onlyNcl": False,
            "lockNcl": False,
        }
    ]
    writes: list[dict[str, Any]] = []

    async def _get_data(self: PowerMasterClient) -> dict[str, Any]:
        return copy.deepcopy(data)

    async def _validate(self: PowerMasterClient) -> None:
        return None

    async def _update(self: PowerMasterClient, schedule: dict[str, Any]) -> None:
        writes.append(schedule)
        data["schedules"][0] = {**data["schedules"][0], **schedule}

    monkeypatch.setattr(PowerMasterClient, "get_data", _get_data)
    monkeypatch.setattr(PowerMasterClient, "async_validate", _validate)
    monkeypatch.setattr(PowerMasterClient, "async_update_schedule", _update)

    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="192.168.254.3", data=ENTRY_DATA, options={}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    entity_id = er.async_get(hass).async_get_entity_id(
        "switch", DOMAIN, "powermaster_192.168.254.3_schedule_7_active"
    )
    assert entity_id is not None
    entity = er.async_get(hass).async_get(entity_id)
    assert entity is not None
    assert entity.entity_category is EntityCategory.CONFIG
    assert hass.states.get(entity_id).state == "on"

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": entity_id}, blocking=True
    )
    await hass.async_block_till_done()

    assert writes and writes[0]["active"] is False
    assert hass.states.get(entity_id).state == "off"


def test_schedule_switch_unavailable_without_row() -> None:
    coordinator = MagicMock()
    coordinator.data = {"schedules": []}
    coordinator.last_update_success = True
    switch = ScheduleActiveSwitch(
        coordinator,
        "192.168.254.3",
        99,
        DeviceInfo(identifiers={(DOMAIN, "192.168.254.3")}),
    )
    assert switch.available is False


def test_schedule_switch_placeholder_uses_row_at_init() -> None:
    coordinator = MagicMock()
    coordinator.data = {
        "schedules": [
            {
                "id": 7,
                "type": 1,
                "active": True,
                "description": "nightly",
            }
        ]
    }
    coordinator.last_update_success = True
    switch = ScheduleActiveSwitch(
        coordinator,
        "192.168.254.3",
        7,
        DeviceInfo(identifiers={(DOMAIN, "192.168.254.3")}),
    )
    assert switch._attr_translation_placeholders == {
        "schedule": "Daily: nightly",
    }
