"""Diagnostics download for PowerMaster+ (credentials and personal data redacted)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from . import PowerMasterConfigEntry

# Contact, location and the name the device was given by its owner.
PERSONAL_FIELDS = {"contact", "location", "deviveName"}
ENTRY_REDACT = {CONF_HOST, CONF_USERNAME, CONF_PASSWORD}
DATA_REDACT = PERSONAL_FIELDS | {CONF_PASSWORD}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: PowerMasterConfigEntry
) -> dict[str, Any]:
    """Return the entry configuration and the last data of every endpoint."""
    return {
        "entry": async_redact_data(dict(entry.data), ENTRY_REDACT),
        "data": async_redact_data(entry.runtime_data.data, DATA_REDACT),
    }
