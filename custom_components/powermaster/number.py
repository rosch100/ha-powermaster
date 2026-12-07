"""Number entity: the safety margin (writable option)."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PowerMasterConfigEntry
from .const import CONF_SAFETY_MARGIN, SECONDS_PER_MINUTE
from .controls import PowerMasterOptionControl
from .device import device_info
from .shutdown_recommendation import OS_SHUTDOWN_CHOICES

# Option changes are written one at a time.
PARALLEL_UPDATES = 1

# Stored in options as seconds; the entity shows minutes (HA duration best practice).
MIN_SAFETY_MARGIN_MINUTES = 0
MAX_SAFETY_MARGIN_MINUTES = OS_SHUTDOWN_CHOICES[-1] // SECONDS_PER_MINUTE


class SafetyMarginNumber(PowerMasterOptionControl, NumberEntity):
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


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PowerMasterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the number entity of the entry."""
    info: DeviceInfo = device_info(entry, entry.runtime_data.data["spec"])
    async_add_entities(
        [SafetyMarginNumber(entry, info, CONF_SAFETY_MARGIN, "safety_margin")]
    )
