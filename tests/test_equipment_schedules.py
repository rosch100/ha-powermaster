"""Connected Equipment and Scheduled Shutdown parsing and switches."""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest
from custom_components.powermaster.client import PowerMasterClient, PowerMasterError
from custom_components.powermaster.const import DOMAIN
from custom_components.powermaster.equipment import (
    equipment_attribute_list,
    equipment_entries,
    equipment_names_summary,
    equipment_public_fields,
    named_equipment,
    shutdown_protected_attribute_list,
    shutdown_protected_equipment,
    shutdown_protected_summary,
)
from custom_components.powermaster.schedules import (
    active_schedules,
    next_restore_datetime,
    next_shutdown_datetime,
    schedule_list,
    schedule_type_name,
    schedules_summary,
)
from custom_components.powermaster.switch import ScheduleActiveSwitch
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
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
    assert shutdown_protected_summary(SAMPLE_DATA) == "HyperV"
    assert equipment_attribute_list(SAMPLE_DATA) == [
        {
            "name": "HyperV",
            "type": "AGENT",
            "address": "169.254.134.198",
            "outlet": 1,
            "bank": "CL",
            "protected": True,
        }
    ]
    assert shutdown_protected_attribute_list(SAMPLE_DATA) == equipment_attribute_list(
        SAMPLE_DATA
    )
    detailed = {
        "id": 9,
        "name": "Nas",
        "type": "REMOTE",
        "address": "192.168.1.10",
        "outletId": 2,
        "bankType": "NCL",
        "protectedSystem": True,
        "location": "Rack A",
        "contact": "ops@example.com",
        "childEquipmentDatas": [],
    }
    assert equipment_public_fields(detailed)["location"] == "Rack A"
    assert equipment_public_fields(detailed)["contact"] == "ops@example.com"


def test_equipment_entries_handles_missing_or_nested_trees() -> None:
    assert equipment_entries({}) == []
    assert equipment_entries({"equipment": "x"}) == []
    assert equipment_entries({"equipment": {}}) == []
    assert equipment_entries({"equipment": {"agent": {}}}) == []
    nested = {
        "equipment": {
            "agent": {
                "childEquipmentDatas": [
                    {
                        "id": 1,
                        "type": "OUTLET",
                        "name": "parent",
                        "protectedSystem": False,
                        "childEquipmentDatas": [
                            {
                                "id": 2,
                                "type": "EMPTY",
                                "name": "",
                                "childEquipmentDatas": "ignore",
                            },
                            {
                                "id": 3,
                                "type": "REMOTE",
                                "name": "child",
                                "protectedSystem": True,
                            },
                        ],
                    }
                ]
            }
        }
    }
    named = named_equipment(nested)
    assert [item["name"] for item in named] == ["parent", "child"]
    assert len(shutdown_protected_equipment(nested)) == 1
    assert equipment_names_summary(nested) == "parent, child"
    assert shutdown_protected_summary(nested) == "child"
    assert (
        equipment_names_summary({"equipment": {"agent": {"childEquipmentDatas": []}}})
        is None
    )
    assert (
        shutdown_protected_summary(
            {"equipment": {"agent": {"childEquipmentDatas": []}}}
        )
        is None
    )


def test_next_shutdown_picks_the_earliest_active_future() -> None:
    now = datetime.now(tz=UTC)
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


def test_schedule_helpers_cover_restore_and_invalid_rows() -> None:
    assert schedule_list({"schedules": "nope"}) == []
    assert schedule_list({"schedules": [1, {"id": 1}]}) == [{"id": 1}]
    assert schedule_type_name({"type": "daily"}) is None
    assert schedule_type_name({"type": 9}) is None
    assert schedules_summary({"schedules": []}) is None
    now = datetime.now(tz=UTC)
    data = {
        "schedules": [
            {
                "id": 1,
                "type": 2,
                "active": True,
                "onActive": True,
                "offTime": 0,
                "onTime": int((now + timedelta(hours=3)).timestamp() * 1000),
                "description": "",
                "bankPresentName": "",
            },
            {
                "id": 2,
                "type": 0,
                "active": True,
                "onActive": False,
                "offTime": "bad",
                "onTime": int((now + timedelta(hours=1)).timestamp() * 1000),
            },
        ]
    }
    restore = next_restore_datetime(data)
    assert restore is not None
    assert abs((restore - (now + timedelta(hours=3))).total_seconds()) < 2
    assert "Weekly" in (schedules_summary(data) or "")
    assert next_shutdown_datetime(data) is None


async def test_schedule_active_switch_is_created_and_writes(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(tz=UTC)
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


async def test_schedule_switch_refresh_and_write_edges() -> None:
    coordinator = MagicMock()
    coordinator.data = None
    coordinator.last_update_success = True
    info = DeviceInfo(identifiers={(DOMAIN, "192.168.254.3")})
    switch = ScheduleActiveSwitch(coordinator, "192.168.254.3", 7, info)
    assert switch._placeholder_label(None) == "?"
    assert switch.is_on is None

    coordinator.data = {
        "schedules": [{"id": 7, "type": 0, "active": False, "description": ""}]
    }
    assert switch._placeholder_label(switch._schedule()) == "Once #7"
    switch._attr_translation_placeholders = {"schedule": "Once #7"}
    switch._refresh_schedule_placeholder()
    coordinator.data["schedules"][0]["description"] = "window"
    switch._refresh_schedule_placeholder()
    assert switch._attr_translation_placeholders["schedule"] == "Once: window"

    async def _fail(_payload: dict[str, Any]) -> None:
        raise PowerMasterError("denied")

    async def _refresh() -> None:
        return None

    coordinator.client.async_update_schedule = _fail
    coordinator.async_request_refresh = _refresh

    with pytest.raises(HomeAssistantError, match="Could not update"):
        await switch.async_turn_on()

    coordinator.data = {"schedules": []}
    with pytest.raises(HomeAssistantError, match="no longer exists"):
        await switch.async_turn_off()
