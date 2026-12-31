"""Diagnostics download for PowerMaster+ (credentials and personal data redacted)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from . import PowerMasterConfigEntry

# Contact, location and the name the device was given by its owner.
# "deviveName" is the spelling the PowerMaster+ API uses (checked in the web UI script);
# do not "correct" it, or the name would not be redacted.
PERSONAL_FIELDS = {"contact", "location", "deviveName"}
# Password of the ESXi host that the shutdown settings can contain.
SECRET_FIELDS = {"esxiPassword"}
ENTRY_REDACT = {CONF_HOST, CONF_USERNAME, CONF_PASSWORD}
DATA_REDACT = PERSONAL_FIELDS | SECRET_FIELDS | {CONF_PASSWORD}
# The connected-equipment endpoint names and addresses the other agents and
# loads hanging on the UPS, not only this device, so it stays out.
DROPPED_DATA_KEYS = ("equipment",)


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: PowerMasterConfigEntry
) -> dict[str, Any]:
    """Return the entry configuration and the last UPS data, without connected equipment."""
    data = {
        key: value
        for key, value in (entry.runtime_data.data or {}).items()
        if key not in DROPPED_DATA_KEYS
    }
    return {
        "entry": async_redact_data(dict(entry.data), ENTRY_REDACT),
        "data": async_redact_data(data, DATA_REDACT),
    }
