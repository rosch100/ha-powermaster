"""Config entry setup: device info, orphaned entities and re-authentication."""

import json
from typing import Any

import pytest
from custom_components.powermaster.client import (
    PowerMasterAuthError,
    PowerMasterClient,
    PowerMasterError,
)
from custom_components.powermaster.const import DOMAIN
from custom_components.powermaster.coordinator import PowerMasterCoordinator
from custom_components.powermaster.diagnostics import async_get_config_entry_diagnostics
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant.common import MockConfigEntry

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

    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, "192.168.254.3"), entry.entry_id
    )
    assert device is not None
    assert device.name == "PowerMaster 500R"
    assert device.manufacturer == "PowerWalker"
    assert device.model == "500R"
    assert device.model_id == "500 VA / 300 W"
    assert device.hw_version == "1.0.2"
    assert device.configuration_url == "http://192.168.254.3:3052/local/"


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


async def test_removing_the_entry_clears_the_selftest_store(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    from custom_components.powermaster.selftest import selftest_store

    entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.254.3", data=ENTRY_DATA)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    store = selftest_store(hass, entry.entry_id)
    await store.async_save({"runtime_seconds": 100})
    assert await store.async_load() is not None

    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert await store.async_load() is None


async def test_diagnostics_redacts_credentials_and_personal_data(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.254.3", data=ENTRY_DATA)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    dumped = json.dumps(diagnostics)

    assert "s3cret!" not in dumped
    assert "192.168.254.3" not in dumped
    assert "admin" not in dumped
    assert "deviveName" not in dumped
    assert diagnostics["data"]["status"]["battery"]["stateText"] == "Not Present"


@pytest.mark.parametrize(
    ("error", "expected_key"),
    [
        (PowerMasterError("challenge request failed: HTTP 500"), "cannot_connect"),
        (PowerMasterAuthError("login failed: HTTP 401"), "invalid_auth"),
    ],
)
async def test_coordinator_errors_use_translation_keys(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    expected_key: str,
) -> None:
    async def _fail(self: PowerMasterClient) -> dict[str, Any]:
        raise error

    monkeypatch.setattr(PowerMasterClient, "get_data", _fail)
    entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.254.3", data=ENTRY_DATA)
    entry.add_to_hass(hass)
    coordinator = PowerMasterCoordinator(
        hass,
        entry,
        PowerMasterClient(
            async_get_clientsession(hass),
            "http://192.168.254.3:3052/local/",
            "admin",
            "s3cret!",
        ),
    )

    with pytest.raises((UpdateFailed, ConfigEntryAuthFailed)) as raised:
        await coordinator._async_update_data()
    assert raised.value.translation_domain == DOMAIN
    assert raised.value.translation_key == expected_key


async def test_failed_unload_is_reported_with_reason(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.254.3", data=ENTRY_DATA)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    async def _refuse_unload(*args: Any, **kwargs: Any) -> bool:
        return False

    monkeypatch.setattr(hass.config_entries, "async_unload_platforms", _refuse_unload)

    assert not await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.FAILED_UNLOAD
