"""YAML import and config entry setup in a real Home Assistant test instance."""

from typing import Any

from custom_components.powermaster.const import DOMAIN
from custom_components.powermaster.sensor import SENSORS
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

CONFIG: dict[str, Any] = {
    "sensor": {
        "platform": "powermaster",
        "host": "192.168.254.3",
        "port": 3052,
        "username": "admin",
        "password": "s3cret!",
    }
}


async def test_yaml_import_creates_entry_and_sensors(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
) -> None:
    assert await async_setup_component(hass, "sensor", CONFIG)
    await hass.async_block_till_done()

    entries = hass.config_entries.async_entries(DOMAIN)
    assert len(entries) == 1
    assert entries[0].state is ConfigEntryState.LOADED
    assert entries[0].unique_id == "192.168.254.3"

    state = hass.states.get("sensor.powermaster_500r_input_voltage")
    assert state is not None
    assert state.state == "231.5"

    created = [
        s for s in hass.states.async_all("sensor") if s.name.startswith("PowerMaster ")
    ]
    # Diagnostic sensors are disabled by default and create no state.
    enabled = [s for s in SENSORS if s.entity_category is None]
    assert len(created) == len(enabled)


async def test_yaml_platform_raises_repair_issue(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    assert await async_setup_component(hass, "sensor", CONFIG)
    await hass.async_block_till_done()

    issue = ir.async_get(hass).async_get_issue(DOMAIN, "yaml_deprecated")
    assert issue is not None
    assert issue.translation_key == "yaml_deprecated"
