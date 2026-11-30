"""PowerMaster+ UPS sensors.

Entities are created from the config entry. A YAML `sensor: platform: powermaster`
block is only imported into a config entry.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import voluptuous as vol
from homeassistant.components.sensor import (
    PLATFORM_SCHEMA,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import SOURCE_IMPORT
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import PowerMasterConfigEntry
from .client import base_url
from .const import DEFAULT_PORT, DOMAIN
from .coordinator import PowerMasterCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(
    {
        vol.Required(CONF_HOST): cv.string,
        vol.Optional(CONF_PORT, default=DEFAULT_PORT): cv.port,
        vol.Required(CONF_USERNAME): cv.string,
        vol.Required(CONF_PASSWORD): cv.string,
    }
)


def _number(value: Any) -> float | None:
    """Extract the first number from strings like '231.5 V' or '50.10 Hz'."""
    if value is None:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", str(value))
    return float(match.group()) if match else None


@dataclass(frozen=True, kw_only=True)
class PMSensorDescription(SensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], Any]
    numeric: bool = True
    # Values that only exist with a battery installed; unavailable without one.
    requires_battery: bool = False


def _battery_present(data: dict[str, Any]) -> bool:
    """True when the UPS reports a battery (not 'Not Present')."""
    return data["status"]["battery"]["stateText"] != "Not Present"


def _first(values: Any) -> Any:
    return values[0] if isinstance(values, list) and values else None


def _text_or_none(value: Any) -> str | None:
    """Return text values; placeholders such as '---' or empty strings become None."""
    if value is None:
        return None
    text = str(value).strip()
    return text if text and text != "---" else None


def _runtime_seconds(calibration: dict[str, Any]) -> int | None:
    """Runtime from the last calibration run; None until a run has finished."""
    if not calibration.get("date"):
        return None
    return (
        int(calibration["runtimeHour"]) * 3600 + int(calibration["runtimeMinute"]) * 60
    )


def _battery_replaced(spec: dict[str, Any]) -> str | None:
    year, month, day = (
        spec.get("batteryReplacedYear"),
        spec.get("batteryReplacedMonth"),
        spec.get("batteryReplacedDay"),
    )
    if not (year and month and day):
        return None
    return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"


_STATUS_SENSORS: tuple[PMSensorDescription, ...] = (
    PMSensorDescription(
        key="input_voltage",
        translation_key="input_voltage",
        value_fn=lambda d: _number(_first(d["status"]["input"]["voltages"])),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="input_frequency",
        translation_key="input_frequency",
        value_fn=lambda d: _number(_first(d["status"]["input"]["frequencies"])),
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="input_state",
        translation_key="input_state",
        value_fn=lambda d: d["status"]["input"]["stateText"],
        numeric=False,
    ),
    PMSensorDescription(
        key="output_voltage",
        translation_key="output_voltage",
        value_fn=lambda d: _number(_first(d["status"]["output"]["voltages"])),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="output_frequency",
        translation_key="output_frequency",
        value_fn=lambda d: _number(_first(d["status"]["output"]["frequencies"])),
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="output_load",
        translation_key="output_load",
        value_fn=lambda d: _number(_first(d["status"]["output"]["loads"])),
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="output_state",
        translation_key="output_state",
        value_fn=lambda d: d["status"]["output"]["stateText"],
        numeric=False,
    ),
    PMSensorDescription(
        key="battery_capacity",
        translation_key="battery_capacity",
        value_fn=lambda d: _number(d["status"]["battery"]["capacity"]),
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        requires_battery=True,
    ),
    PMSensorDescription(
        key="battery_voltage",
        translation_key="battery_voltage",
        value_fn=lambda d: _number(d["status"]["battery"]["voltage"]),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        requires_battery=True,
    ),
    PMSensorDescription(
        key="battery_runtime",
        translation_key="battery_runtime",
        value_fn=lambda d: d["status"]["battery"]["remainingRunTimeInSecs"],
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        requires_battery=True,
    ),
    PMSensorDescription(
        key="battery_state",
        translation_key="battery_state",
        value_fn=lambda d: d["status"]["battery"]["stateText"],
        numeric=False,
    ),
    PMSensorDescription(
        key="ups_state",
        translation_key="ups_state",
        value_fn=lambda d: d["status"]["system"]["stateText"],
        numeric=False,
    ),
)

_SPEC_SENSORS: tuple[PMSensorDescription, ...] = (
    PMSensorDescription(
        key="battery_replaced",
        translation_key="battery_replaced",
        value_fn=lambda d: _battery_replaced(d["spec"]),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
        requires_battery=True,
    ),
    PMSensorDescription(
        key="next_battery_replacement",
        translation_key="next_battery_replacement",
        value_fn=lambda d: _text_or_none(d["spec"]["nextReplacementDate"]),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

_CONFIG_SENSORS: tuple[PMSensorDescription, ...] = (
    PMSensorDescription(
        key="output_voltage_setpoint",
        translation_key="output_voltage_setpoint",
        value_fn=lambda d: _number(
            d["configuration"]["suppliedPowerConfiguration"]["outputVolt"]
        ),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="frequency_mode",
        translation_key="frequency_mode",
        value_fn=lambda d: _text_or_none(
            d["configuration"]["suppliedPowerConfiguration"]["frequencyMode"]
        ),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="utility_voltage_upper",
        translation_key="utility_voltage_upper",
        value_fn=lambda d: _number(
            d["configuration"]["powerFailureConditionConfiguration"][
                "utilityVoltUpperBound"
            ]
        ),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="utility_voltage_lower",
        translation_key="utility_voltage_lower",
        value_fn=lambda d: _number(
            d["configuration"]["powerFailureConditionConfiguration"][
                "utilityVoltLowerBound"
            ]
        ),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="low_battery_threshold",
        translation_key="low_battery_threshold",
        value_fn=lambda d: _number(
            d["configuration"]["batteryConfiguration"]["lowBatteryThreshold"]
        ),
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        requires_battery=True,
    ),
    PMSensorDescription(
        key="battery_test_period",
        translation_key="battery_test_period",
        value_fn=lambda d: _number(
            d["configuration"]["batteryConfiguration"]["batteryTestPeriod"]
        ),
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        entity_category=EntityCategory.DIAGNOSTIC,
        requires_battery=True,
    ),
)

_OTHER_SENSORS: tuple[PMSensorDescription, ...] = (
    PMSensorDescription(
        key="energy_total",
        translation_key="energy_total",
        value_fn=lambda d: _number(d["energy"]["totalEnergyUse"]),
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
    ),
    PMSensorDescription(
        key="co2_total",
        translation_key="co2_total",
        value_fn=lambda d: _number(d["energy"]["totalCo2Emission"]),
        native_unit_of_measurement="kg",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="last_event",
        translation_key="last_event",
        value_fn=lambda d: _text_or_none(
            (_first(d["events"]) or {}).get("description")
        ),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="warning_count",
        translation_key="warning_count",
        value_fn=lambda d: len(d["summary"]["summaryWarningMsg"]),
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

_CALIBRATION_SENSORS: tuple[PMSensorDescription, ...] = (
    PMSensorDescription(
        key="runtime_estimate",
        translation_key="runtime_estimate",
        value_fn=lambda d: _runtime_seconds(d["calibration"]),
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        entity_category=EntityCategory.DIAGNOSTIC,
        requires_battery=True,
    ),
    PMSensorDescription(
        key="runtime_calibration_date",
        translation_key="runtime_calibration_date",
        value_fn=lambda d: _text_or_none(d["calibration"]["date"]),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
        requires_battery=True,
    ),
    PMSensorDescription(
        key="runtime_calibration_result",
        translation_key="runtime_calibration_result",
        value_fn=lambda d: _text_or_none(d["calibration"]["testResult"]),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
        requires_battery=True,
    ),
)

SENSORS: tuple[PMSensorDescription, ...] = (
    *_STATUS_SENSORS,
    *_SPEC_SENSORS,
    *_CONFIG_SENSORS,
    *_OTHER_SENSORS,
    *_CALIBRATION_SENSORS,
)


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Import the YAML configuration into a config entry."""
    _LOGGER.warning(
        "PowerMaster+ YAML configuration is deprecated; it is imported into the UI. "
        "Remove the `platform: powermaster` block from configuration.yaml afterwards"
    )
    hass.async_create_task(
        hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_IMPORT},
            data={
                CONF_HOST: config[CONF_HOST],
                CONF_PORT: config[CONF_PORT],
                CONF_USERNAME: config[CONF_USERNAME],
                CONF_PASSWORD: config[CONF_PASSWORD],
            },
        )
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PowerMasterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the sensors of a config entry and drop entities no longer offered."""
    coordinator = entry.runtime_data
    host = entry.data[CONF_HOST]
    valid_ids = {f"powermaster_{host}_{description.key}" for description in SENSORS}
    registry = er.async_get(hass)
    for registry_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if registry_entry.unique_id not in valid_ids:
            registry.async_remove(registry_entry.entity_id)

    device_info = _device_info(entry, coordinator.data["spec"])
    _sync_device_name(hass, host, device_info["name"])
    async_add_entities(
        PowerMasterSensor(coordinator, description, host, device_info)
        for description in SENSORS
    )


def _sync_device_name(hass: HomeAssistant, host: str, name: str) -> None:
    """Home Assistant applies a device name only when the device is created.

    Devices created by an earlier version keep their old name, so it is updated
    here. A name the user set in Home Assistant (name_by_user) is kept.
    """
    registry = dr.async_get(hass)
    device = registry.async_get_device(identifiers={(DOMAIN, host)})
    if device is None or device.name_by_user is not None or device.name == name:
        return
    registry.async_update_device(device.id, name=name)


def _device_info(entry: PowerMasterConfigEntry, spec: dict[str, Any]) -> DeviceInfo:
    """Device page information from ups/spec (static data, not sensors)."""
    host = entry.data[CONF_HOST]
    return DeviceInfo(
        identifiers={(DOMAIN, host)},
        manufacturer="PowerWalker",
        name=f"PowerMaster {spec['upsModel']}",
        model=_text_or_none(spec["upsModel"]),
        model_id=_text_or_none(spec["ratingPower"]),
        hw_version=_text_or_none(spec["hardwareVersion"]),
        configuration_url=base_url(host, entry.data[CONF_PORT]),
    )


class PowerMasterSensor(CoordinatorEntity[PowerMasterCoordinator], SensorEntity):
    """One PowerMaster+ value."""

    entity_description: PMSensorDescription

    def __init__(
        self,
        coordinator: PowerMasterCoordinator,
        description: PMSensorDescription,
        host: str,
        device_info: DeviceInfo,
    ) -> None:
        super().__init__(coordinator)
        self._description = description
        self.entity_description = description
        # Device "PowerMaster" + entity name "Input voltage" yields the entity ID
        # sensor.powermaster_input_voltage, as the YAML setup did before.
        self._attr_has_entity_name = True
        self._attr_unique_id = f"powermaster_{host}_{description.key}"
        # As with the NUT integration: diagnostic values are disabled by default.
        self._attr_entity_registry_enabled_default = description.entity_category is None
        self._attr_device_info = device_info

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        if self._description.requires_battery:
            return _battery_present(self.coordinator.data)
        return True

    @property
    def native_value(self) -> Any:
        data = self.coordinator.data
        if data is None:
            return None
        value = self._description.value_fn(data)
        if self._description.numeric:
            return _number(value)
        return value
