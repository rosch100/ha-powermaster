"""Persisted outcomes of short diagnostic actions (alarm / command file test)."""

from __future__ import annotations

from typing import Any, Final

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN

DIAGNOSTIC_ACTIONS_STORAGE_VERSION: Final = 1


def diagnostic_actions_store(
    hass: HomeAssistant, entry_id: str
) -> Store[dict[str, Any]]:
    """Persistent diagnostic-action record for one config entry."""
    return Store(
        hass,
        DIAGNOSTIC_ACTIONS_STORAGE_VERSION,
        f"{DOMAIN}_diagnostic_actions_{entry_id}",
    )


def empty_diagnostic_actions_state() -> dict[str, Any]:
    """Initial store content before any alarm or command file test."""
    return {
        "last_alarm_test": None,
        "last_command_test": None,
        "last_command_test_result": None,
    }


def alarm_test_recorded_at() -> str:
    """UTC ISO timestamp for a successful alarm test start."""
    return dt_util.utcnow().isoformat()
