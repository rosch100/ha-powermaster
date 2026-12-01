"""PowerMaster+ UPS sensors. Entities are created from the config entry."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    CONF_HOST,
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PowerMasterConfigEntry
from .coordinator import PowerMasterCoordinator
from .device import device_info, text_or_none
from .entity import PowerMasterEntity
from .values import calibrated_runtime_seconds, number_from_text

# Entities only read the coordinator's data, so there is no parallel update limit.
PARALLEL_UPDATES = 0

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class PMSensorDescription(SensorEntityDescription):
    value_fn: Callable[[dict[str, Any]], Any]
    numeric: bool = True
    # Values that only exist with a battery installed; unavailable without one.
    requires_battery: bool = False


def _first(values: Any) -> Any:
    return values[0] if isinstance(values, list) and values else None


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
        value_fn=lambda d: number_from_text(_first(d["status"]["input"]["voltages"])),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=True,
    ),
    PMSensorDescription(
        key="input_frequency",
        translation_key="input_frequency",
        value_fn=lambda d: number_from_text(
            _first(d["status"]["input"]["frequencies"])
        ),
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
    ),
    PMSensorDescription(
        key="input_state",
        translation_key="input_state",
        value_fn=lambda d: d["status"]["input"]["stateText"],
        numeric=False,
        entity_registry_enabled_default=True,
    ),
    PMSensorDescription(
        key="output_voltage",
        translation_key="output_voltage",
        value_fn=lambda d: number_from_text(_first(d["status"]["output"]["voltages"])),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
    ),
    PMSensorDescription(
        key="output_frequency",
        translation_key="output_frequency",
        value_fn=lambda d: number_from_text(
            _first(d["status"]["output"]["frequencies"])
        ),
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
    ),
    PMSensorDescription(
        key="output_load",
        translation_key="output_load",
        value_fn=lambda d: number_from_text(_first(d["status"]["output"]["loads"])),
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=True,
    ),
    PMSensorDescription(
        key="output_state",
        translation_key="output_state",
        value_fn=lambda d: d["status"]["output"]["stateText"],
        numeric=False,
        entity_registry_enabled_default=True,
    ),
    PMSensorDescription(
        key="battery_capacity",
        translation_key="battery_capacity",
        value_fn=lambda d: number_from_text(d["status"]["battery"]["capacity"]),
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        requires_battery=True,
        entity_registry_enabled_default=True,
    ),
    PMSensorDescription(
        key="battery_voltage",
        translation_key="battery_voltage",
        value_fn=lambda d: number_from_text(d["status"]["battery"]["voltage"]),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        requires_battery=True,
        entity_registry_enabled_default=False,
    ),
    PMSensorDescription(
        key="battery_runtime",
        translation_key="battery_runtime",
        value_fn=lambda d: d["status"]["battery"]["remainingRunTimeInSecs"],
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        requires_battery=True,
        entity_registry_enabled_default=True,
    ),
    PMSensorDescription(
        key="battery_state",
        translation_key="battery_state",
        value_fn=lambda d: d["status"]["battery"]["stateText"],
        numeric=False,
        entity_registry_enabled_default=True,
    ),
    PMSensorDescription(
        key="ups_state",
        translation_key="ups_state",
        value_fn=lambda d: d["status"]["system"]["stateText"],
        numeric=False,
        entity_registry_enabled_default=True,
    ),
)

_SPEC_SENSORS: tuple[PMSensorDescription, ...] = (
    PMSensorDescription(
        key="battery_replaced",
        translation_key="battery_replaced",
        value_fn=lambda d: _battery_replaced(d["spec"]),
        numeric=False,
        requires_battery=True,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    PMSensorDescription(
        key="next_battery_replacement",
        translation_key="next_battery_replacement",
        value_fn=lambda d: text_or_none(d["spec"]["nextReplacementDate"]),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)

_CONFIG_SENSORS: tuple[PMSensorDescription, ...] = (
    PMSensorDescription(
        key="output_voltage_setpoint",
        translation_key="output_voltage_setpoint",
        value_fn=lambda d: number_from_text(
            d["configuration"]["suppliedPowerConfiguration"]["outputVolt"]
        ),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    PMSensorDescription(
        key="frequency_mode",
        translation_key="frequency_mode",
        value_fn=lambda d: text_or_none(
            d["configuration"]["suppliedPowerConfiguration"]["frequencyMode"]
        ),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    PMSensorDescription(
        key="utility_voltage_upper",
        translation_key="utility_voltage_upper",
        value_fn=lambda d: number_from_text(
            d["configuration"]["powerFailureConditionConfiguration"][
                "utilityVoltUpperBound"
            ]
        ),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    PMSensorDescription(
        key="utility_voltage_lower",
        translation_key="utility_voltage_lower",
        value_fn=lambda d: number_from_text(
            d["configuration"]["powerFailureConditionConfiguration"][
                "utilityVoltLowerBound"
            ]
        ),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    PMSensorDescription(
        key="low_battery_threshold",
        translation_key="low_battery_threshold",
        value_fn=lambda d: number_from_text(
            d["configuration"]["batteryConfiguration"]["lowBatteryThreshold"]
        ),
        native_unit_of_measurement=PERCENTAGE,
        requires_battery=True,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=True,
    ),
    PMSensorDescription(
        key="device_shutdown_time",
        translation_key="device_shutdown_time",
        value_fn=lambda d: d["shutdown"].get("necessaryShutdownTime"),
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=True,
    ),
    PMSensorDescription(
        key="battery_test_period",
        translation_key="battery_test_period",
        value_fn=lambda d: number_from_text(
            d["configuration"]["batteryConfiguration"]["batteryTestPeriod"]
        ),
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        requires_battery=True,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)

_OTHER_SENSORS: tuple[PMSensorDescription, ...] = (
    PMSensorDescription(
        key="energy_total",
        translation_key="energy_total",
        value_fn=lambda d: number_from_text(d["energy"]["totalEnergyUse"]),
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        entity_registry_enabled_default=True,
    ),
    PMSensorDescription(
        key="co2_total",
        translation_key="co2_total",
        value_fn=lambda d: number_from_text(d["energy"]["totalCo2Emission"]),
        native_unit_of_measurement="kg",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    PMSensorDescription(
        key="last_event",
        translation_key="last_event",
        value_fn=lambda d: text_or_none((_first(d["events"]) or {}).get("description")),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    PMSensorDescription(
        key="warning_count",
        translation_key="warning_count",
        value_fn=lambda d: len(d["summary"]["summaryWarningMsg"]),
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)

_CALIBRATION_SENSORS: tuple[PMSensorDescription, ...] = (
    PMSensorDescription(
        key="runtime_estimate",
        translation_key="runtime_estimate",
        value_fn=lambda d: calibrated_runtime_seconds(d["calibration"]),
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        requires_battery=True,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    PMSensorDescription(
        key="runtime_calibration_date",
        translation_key="runtime_calibration_date",
        value_fn=lambda d: text_or_none(d["calibration"]["date"]),
        numeric=False,
        requires_battery=True,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    PMSensorDescription(
        key="runtime_calibration_result",
        translation_key="runtime_calibration_result",
        value_fn=lambda d: text_or_none(d["calibration"]["testResult"]),
        numeric=False,
        requires_battery=True,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)

_SHUTDOWN_SENSORS: tuple[PMSensorDescription, ...] = (
    PMSensorDescription(
        key="recommended_shutdown_time",
        translation_key="recommended_shutdown_time",
        value_fn=lambda d: d["recommendation"]["shutdown_time"],
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        entity_registry_enabled_default=True,
    ),
    PMSensorDescription(
        key="battery_reserve",
        translation_key="battery_reserve",
        value_fn=lambda d: d["recommendation"]["battery_reserve"],
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        requires_battery=True,
        entity_registry_enabled_default=True,
    ),
)

SENSORS: tuple[PMSensorDescription, ...] = (
    *_STATUS_SENSORS,
    *_SPEC_SENSORS,
    *_CONFIG_SENSORS,
    *_OTHER_SENSORS,
    *_CALIBRATION_SENSORS,
    *_SHUTDOWN_SENSORS,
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
        if (
            registry_entry.domain == "sensor"
            and registry_entry.unique_id not in valid_ids
        ):
            registry.async_remove(registry_entry.entity_id)

    info = device_info(entry, coordinator.data["spec"])
    async_add_entities(
        PowerMasterSensor(coordinator, description, host, info)
        for description in SENSORS
    )


class PowerMasterSensor(PowerMasterEntity, SensorEntity):
    """One PowerMaster+ value."""

    entity_description: PMSensorDescription

    def __init__(
        self,
        coordinator: PowerMasterCoordinator,
        description: PMSensorDescription,
        host: str,
        device_info: DeviceInfo,
    ) -> None:
        super().__init__(
            coordinator,
            unique_id=f"powermaster_{host}_{description.key}",
            device_info=device_info,
            requires_battery=description.requires_battery,
        )
        self.entity_description = description
        # The default is set per description; see the sensor groups above.
        self._attr_entity_registry_enabled_default = (
            description.entity_registry_enabled_default
        )

    @property
    def native_value(self) -> Any:
        data = self.coordinator.data
        if data is None:
            return None
        value = self.entity_description.value_fn(data)
        if self.entity_description.numeric:
            return number_from_text(value)
        return value
