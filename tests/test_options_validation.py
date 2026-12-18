"""Options schema: command file and ping target validation."""

from __future__ import annotations

import pytest
import voluptuous as vol
from custom_components.powermaster.config_flow import OPTIONS_SCHEMA
from custom_components.powermaster.const import (
    CONF_ASSUMED_OS_SHUTDOWN,
    CONF_AUTO_APPLY_SHUTDOWN_SETTINGS,
    CONF_COMMAND_FILE,
    CONF_PING_TARGET,
    CONF_SAFETY_MARGIN,
    CONF_TURN_OFF_UPS,
)


def _base_options(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        CONF_AUTO_APPLY_SHUTDOWN_SETTINGS: False,
        CONF_SAFETY_MARGIN: 3,
        CONF_ASSUMED_OS_SHUTDOWN: "180",
        CONF_TURN_OFF_UPS: True,
        CONF_COMMAND_FILE: "default",
        CONF_PING_TARGET: "",
    }
    data.update(overrides)
    return data


def test_options_accept_plain_command_file_and_empty_ping() -> None:
    assert OPTIONS_SCHEMA(_base_options())[CONF_COMMAND_FILE] == "default"


def test_options_reject_path_like_command_file() -> None:
    with pytest.raises(vol.Invalid):
        OPTIONS_SCHEMA(_base_options(**{CONF_COMMAND_FILE: "../evil.cmd"}))


def test_options_reject_invalid_ping_target() -> None:
    with pytest.raises(vol.Invalid):
        OPTIONS_SCHEMA(_base_options(**{CONF_PING_TARGET: "evil;rm"}))
