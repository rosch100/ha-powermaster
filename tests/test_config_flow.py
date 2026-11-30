"""Config flow: UI setup, errors, YAML import and re-authentication."""

from typing import Any

import pytest
from custom_components.powermaster.client import (
    PowerMasterAuthError,
    PowerMasterClient,
    PowerMasterError,
)
from custom_components.powermaster.const import DOMAIN
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

USER_INPUT: dict[str, Any] = {
    CONF_HOST: "192.168.254.3",
    CONF_PORT: 3052,
    CONF_USERNAME: "admin",
    CONF_PASSWORD: "s3cret!",
}


def _fail_validate(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    async def _validate(self: PowerMasterClient) -> None:
        raise error

    monkeypatch.setattr(PowerMasterClient, "async_validate", _validate)


async def test_user_flow_creates_entry(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "PowerMaster+ 192.168.254.3"
    assert result["data"] == USER_INPUT


async def test_user_flow_invalid_auth(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fail_validate(monkeypatch, PowerMasterAuthError("login failed: HTTP 401"))
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}


async def test_user_flow_cannot_connect(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fail_validate(monkeypatch, PowerMasterError("challenge request failed"))
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_flow_aborts_when_already_configured(
    hass: HomeAssistant, enable_custom_integrations: None
) -> None:
    MockConfigEntry(
        domain=DOMAIN, unique_id="192.168.254.3", data=USER_INPUT
    ).add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_import_creates_entry(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_IMPORT}, data=USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == USER_INPUT


async def test_import_aborts_on_invalid_auth(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fail_validate(monkeypatch, PowerMasterAuthError("login failed: HTTP 401"))
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_IMPORT}, data=USER_INPUT
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "invalid_auth"


async def test_import_keeps_entry_when_ups_is_offline(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unreachable UPS must not drop the import; the entry retries on its own."""
    _fail_validate(monkeypatch, PowerMasterError("not reachable"))

    async def _get_data(self: PowerMasterClient) -> dict[str, Any]:
        raise PowerMasterError("not reachable")

    monkeypatch.setattr(PowerMasterClient, "get_data", _get_data)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_IMPORT}, data=USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_reauth_updates_password(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.254.3", data=USER_INPUT)
    entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
        data=entry.data,
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "new-pass"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_PASSWORD] == "new-pass"
    assert entry.data[CONF_USERNAME] == "admin"


async def test_user_flow_recovers_after_wrong_password(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_api: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts: list[int] = []

    async def _validate_second_try(self: PowerMasterClient) -> None:
        attempts.append(1)
        if len(attempts) == 1:
            raise PowerMasterAuthError("login failed: HTTP 401")

    monkeypatch.setattr(PowerMasterClient, "async_validate", _validate_second_try)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["errors"] == {"base": "invalid_auth"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_reconfigure_updates_port_and_password(
    hass: HomeAssistant, enable_custom_integrations: None, fake_api: None
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.254.3", data=USER_INPUT)
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_PORT: 3053, CONF_USERNAME: "admin", CONF_PASSWORD: "new-pw"},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_PORT] == 3053
    assert entry.data[CONF_PASSWORD] == "new-pw"
    assert entry.data[CONF_HOST] == "192.168.254.3"


async def test_reconfigure_wrong_password_shows_error(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fail_validate(monkeypatch, PowerMasterAuthError("login failed: HTTP 401"))
    entry = MockConfigEntry(domain=DOMAIN, unique_id="192.168.254.3", data=USER_INPUT)
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        },
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_PORT: 3052, CONF_USERNAME: "admin", CONF_PASSWORD: "wrong"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}
    assert entry.data[CONF_PASSWORD] == "s3cret!"
