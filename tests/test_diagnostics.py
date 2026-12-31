"""Diagnostics download: connected equipment dropped, sensitive data redacted."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from custom_components.powermaster.diagnostics import async_get_config_entry_diagnostics
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME


@pytest.mark.asyncio
async def test_diagnostics_drops_connected_equipment() -> None:
    data = {
        "status": {"battery": {"stateText": "Normal"}},
        "configuration": {
            "deviveName": "Living room UPS",
            "contact": "owner@example.com",
            "location": "Hallway",
        },
        "shutdown": {"esxiPassword": "esxi-secret"},
        # Names and addresses other agents/loads on this UPS.
        "equipment": {
            "agent": {
                "name": "other-host",
                "address": "10.0.0.9",
                "childEquipmentDatas": [
                    {"name": "other-load", "address": "10.0.0.10"},
                ],
            }
        },
    }
    entry = SimpleNamespace(
        data={
            CONF_HOST: "ups.example",
            CONF_USERNAME: "admin",
            CONF_PASSWORD: "s3cret!",
        },
        runtime_data=SimpleNamespace(data=data),
    )

    result = await async_get_config_entry_diagnostics(MagicMock(), entry)
    dumped = str(result)

    assert "equipment" not in result["data"]
    assert "other-host" not in dumped
    assert "other-load" not in dumped
    assert "10.0.0.9" not in dumped
    assert "10.0.0.10" not in dumped
    assert "ups.example" not in dumped
    assert "s3cret!" not in dumped
    assert "esxi-secret" not in dumped
    assert "owner@example.com" not in dumped
    assert result["data"]["status"]["battery"]["stateText"] == "Normal"
    # Dropping the key must not mutate the coordinator's live data.
    assert "equipment" in data
