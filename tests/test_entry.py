"""Config entry setup: device info, orphaned entities and re-authentication."""

from typing import Any

import pytest
from custom_components.powermaster.client import PowerMasterAuthError, PowerMasterClient
from custom_components.powermaster.const import DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

ENTRY_DATA: dict[str, Any] = {
    CONF_HOST: "192.168.254.3",
    CONF_PORT: 3052,
    CONF_USERNAME: "admin",
    CONF_PASSWORD: "s3cret!",
}


async def test_device_info_comes_from_ups_spec(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.254.3", data=ENTRY_DATA)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    device = dr.async_get(hass).async_get_device(
        identifiers={(DOMAIN, "192.168.254.3")}
    )
    assert device is not None
    assert device.name == "PowerMaster 500R"
    assert device.manufacturer == "PowerWalker"
    assert device.model == "500R"
    assert device.model_id == "500 VA / 300 W"
    assert device.hw_version == "1.0.2"
    assert device.configuration_url == "http://192.168.254.3:3052/local/"


async def test_existing_device_gets_model_name(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    """A device created by an earlier version gets the new name."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.254.3", data=ENTRY_DATA)
    entry.add_to_hass(hass)
    registry = dr.async_get(hass)
    registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "192.168.254.3")},
        name="PowerMaster",
    )

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    device = registry.async_get_device(identifiers={(DOMAIN, "192.168.254.3")})
    assert device is not None
    assert device.name == "PowerMaster 500R"


async def test_orphaned_entities_are_removed(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    """Entities of sensors that were removed from the integration disappear."""
    entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.254.3", data=ENTRY_DATA)
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "powermaster_192.168.254.3_ups_model",
        config_entry=entry,
    )

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert (
        registry.async_get_entity_id(
            "sensor", DOMAIN, "powermaster_192.168.254.3_ups_model"
        )
        is None
    )
    assert (
        registry.async_get_entity_id(
            "sensor", DOMAIN, "powermaster_192.168.254.3_input_voltage"
        )
        is not None
    )


async def test_rejected_password_starts_reauth(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _validate(self: PowerMasterClient) -> None:
        return None

    async def _get_data(self: PowerMasterClient) -> dict[str, Any]:
        raise PowerMasterAuthError("login failed: HTTP 401")

    monkeypatch.setattr(PowerMasterClient, "async_validate", _validate)
    monkeypatch.setattr(PowerMasterClient, "get_data", _get_data)

    entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.254.3", data=ENTRY_DATA)
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_ERROR
    reauth_flows = [
        flow
        for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
        if flow["context"]["source"] == "reauth"
    ]
    assert len(reauth_flows) == 1


async def test_entry_can_be_unloaded_and_reloaded(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.254.3", data=ENTRY_DATA)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
