"""YAML platform setup in a real Home Assistant test instance."""

from typing import Any

import pytest
from custom_components.powermaster.sensor import SENSORS, PowerMasterClient
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from test_sensors import SAMPLE_DATA

CONFIG: dict[str, Any] = {
    "sensor": {
        "platform": "powermaster",
        "host": "192.168.254.3",
        "port": 3052,
        "username": "admin",
        "password": "s3cret!",
    }
}


@pytest.fixture
def fake_data(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _get_data(self: PowerMasterClient) -> dict[str, Any]:
        return SAMPLE_DATA

    monkeypatch.setattr(PowerMasterClient, "get_data", _get_data)


@pytest.mark.parametrize("expected_lingering_timers", [True])
async def test_yaml_platform_creates_all_sensors(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    fake_data: None,
    expected_lingering_timers: bool,
) -> None:
    """The coordinator keeps its 60 s refresh timer, which is expected here."""
    assert await async_setup_component(hass, "sensor", CONFIG)
    await hass.async_block_till_done()

    state = hass.states.get("sensor.powermaster_input_voltage")
    assert state is not None
    assert state.state == "231.5"

    created = [
        s for s in hass.states.async_all("sensor") if s.name.startswith("PowerMaster ")
    ]
    assert len(created) == len(SENSORS)
