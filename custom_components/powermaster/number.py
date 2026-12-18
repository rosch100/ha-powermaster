"""Number entities: safety margin and battery self test interval (writable options)."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PowerMasterConfigEntry
from .const import (
    CONF_SAFETY_MARGIN,
    CONF_SELFTEST_INTERVAL_DAYS,
    MAX_SELFTEST_INTERVAL_DAYS,
    MIN_SELFTEST_INTERVAL_DAYS,
    SECONDS_PER_MINUTE,
)
from .controls import OptionControl
from .device import device_info
from .shutdown_recommendation import OS_SHUTDOWN_CHOICES

# Option changes are written one at a time.
PARALLEL_UPDATES = 1

# Stored in options as seconds; the entity shows minutes (HA duration best practice).
MIN_SAFETY_MARGIN_MINUTES = 0
MAX_SAFETY_MARGIN_MINUTES = OS_SHUTDOWN_CHOICES[-1] // SECONDS_PER_MINUTE


class SafetyMarginNumber(OptionControl, NumberEntity):
    """Minutes added to the assumed OS shutdown time."""

    _attr_mode = NumberMode.BOX
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_native_min_value = MIN_SAFETY_MARGIN_MINUTES
    _attr_native_max_value = MAX_SAFETY_MARGIN_MINUTES
    _attr_native_step = 1

    @property
    def native_value(self) -> float:
        return float(self._current) / SECONDS_PER_MINUTE

    async def async_set_native_value(self, value: float) -> None:
        # Minutes ↔ seconds: round-trip fractional display (e.g. 239 s → 3.983 min)
        # instead of truncating with int(minutes) * 60.
        self._store(round(value * SECONDS_PER_MINUTE))


class SelfTestIntervalNumber(OptionControl, NumberEntity):
    """Days between two scheduled battery self tests."""

    _attr_mode = NumberMode.BOX
    _attr_native_unit_of_measurement = UnitOfTime.DAYS
    _attr_native_min_value = MIN_SELFTEST_INTERVAL_DAYS
    _attr_native_max_value = MAX_SELFTEST_INTERVAL_DAYS
    _attr_native_step = 1

    @property
    def native_value(self) -> float:
        return float(self._current)

    async def async_set_native_value(self, value: float) -> None:
        self._store(int(value))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PowerMasterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the number entities of the entry."""
    info: DeviceInfo = device_info(entry, entry.runtime_data.data["spec"])
    async_add_entities(
        [
            SafetyMarginNumber(entry, info, CONF_SAFETY_MARGIN, "safety_margin"),
            SelfTestIntervalNumber(
                entry, info, CONF_SELFTEST_INTERVAL_DAYS, "selftest_interval"
            ),
        ]
    )
