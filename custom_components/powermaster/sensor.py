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
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import PowerMasterConfigEntry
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
        name="Input voltage",
        value_fn=lambda d: _number(_first(d["status"]["input"]["voltages"])),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="input_frequency",
        name="Input frequency",
        value_fn=lambda d: _number(_first(d["status"]["input"]["frequencies"])),
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="input_state",
        name="Input state",
        value_fn=lambda d: d["status"]["input"]["stateText"],
        numeric=False,
    ),
    PMSensorDescription(
        key="output_voltage",
        name="Output voltage",
        value_fn=lambda d: _number(_first(d["status"]["output"]["voltages"])),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="output_frequency",
        name="Output frequency",
        value_fn=lambda d: _number(_first(d["status"]["output"]["frequencies"])),
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="output_load",
        name="Output load",
        value_fn=lambda d: _number(_first(d["status"]["output"]["loads"])),
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="output_state",
        name="Output state",
        value_fn=lambda d: d["status"]["output"]["stateText"],
        numeric=False,
    ),
    PMSensorDescription(
        key="battery_capacity",
        name="Battery capacity",
        value_fn=lambda d: _number(d["status"]["battery"]["capacity"]),
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="battery_voltage",
        name="Battery voltage",
        value_fn=lambda d: _number(d["status"]["battery"]["voltage"]),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="battery_runtime",
        name="Battery runtime",
        value_fn=lambda d: d["status"]["battery"]["remainingRunTimeInSecs"],
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="battery_state",
        name="Battery state",
        value_fn=lambda d: d["status"]["battery"]["stateText"],
        numeric=False,
    ),
    PMSensorDescription(
        key="ups_state",
        name="UPS state",
        value_fn=lambda d: d["status"]["system"]["stateText"],
        numeric=False,
    ),
)

_SPEC_SENSORS: tuple[PMSensorDescription, ...] = (
    PMSensorDescription(
        key="ups_model",
        name="UPS model",
        value_fn=lambda d: _text_or_none(d["spec"]["upsModel"]),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="ups_type",
        name="UPS type",
        value_fn=lambda d: _text_or_none(d["spec"]["upsType"]),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="rating_power",
        name="Rated power",
        value_fn=lambda d: _text_or_none(d["spec"]["ratingPower"]),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="rating_voltage",
        name="Rated voltage",
        value_fn=lambda d: _number(d["spec"]["ratingVolt"]),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="rating_frequency",
        name="Rated frequency",
        value_fn=lambda d: _text_or_none(d["spec"]["ratingFreq"]),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="max_current",
        name="Maximum current",
        value_fn=lambda d: _number(d["spec"]["maxCurrent"]),
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        device_class=SensorDeviceClass.CURRENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="hardware_version",
        name="Hardware version",
        value_fn=lambda d: _text_or_none(d["spec"]["hardwareVersion"]),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="battery_replaced",
        name="Battery replaced",
        value_fn=lambda d: _battery_replaced(d["spec"]),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="next_battery_replacement",
        name="Next battery replacement",
        value_fn=lambda d: _text_or_none(d["spec"]["nextReplacementDate"]),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

_CONFIG_SENSORS: tuple[PMSensorDescription, ...] = (
    PMSensorDescription(
        key="output_voltage_setpoint",
        name="Output voltage setpoint",
        value_fn=lambda d: _number(
            d["configuration"]["suppliedPowerConfiguration"]["outputVolt"]
        ),
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="frequency_mode",
        name="Frequency mode",
        value_fn=lambda d: _text_or_none(
            d["configuration"]["suppliedPowerConfiguration"]["frequencyMode"]
        ),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="utility_voltage_upper",
        name="Utility voltage upper limit",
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
        name="Utility voltage lower limit",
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
        name="Low battery threshold",
        value_fn=lambda d: _number(
            d["configuration"]["batteryConfiguration"]["lowBatteryThreshold"]
        ),
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="battery_test_period",
        name="Battery test period",
        value_fn=lambda d: _number(
            d["configuration"]["batteryConfiguration"]["batteryTestPeriod"]
        ),
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

_OTHER_SENSORS: tuple[PMSensorDescription, ...] = (
    PMSensorDescription(
        key="energy_total",
        name="Energy used",
        value_fn=lambda d: _number(d["energy"]["totalEnergyUse"]),
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL,
    ),
    PMSensorDescription(
        key="co2_total",
        name="CO2 emission",
        value_fn=lambda d: _number(d["energy"]["totalCo2Emission"]),
        native_unit_of_measurement="kg",
        state_class=SensorStateClass.TOTAL,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="last_event",
        name="Last event",
        value_fn=lambda d: _text_or_none(
            (_first(d["events"]) or {}).get("description")
        ),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="warning_count",
        name="Warning count",
        value_fn=lambda d: len(d["summary"]["summaryWarningMsg"]),
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

_CALIBRATION_SENSORS: tuple[PMSensorDescription, ...] = (
    PMSensorDescription(
        key="runtime_estimate",
        name="Runtime estimate",
        value_fn=lambda d: _runtime_seconds(d["calibration"]),
        native_unit_of_measurement=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="runtime_calibration_date",
        name="Runtime calibration date",
        value_fn=lambda d: _text_or_none(d["calibration"]["date"]),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    PMSensorDescription(
        key="runtime_calibration_result",
        name="Runtime calibration result",
        value_fn=lambda d: _text_or_none(d["calibration"]["testResult"]),
        numeric=False,
        entity_category=EntityCategory.DIAGNOSTIC,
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
    """Create the sensors of a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        PowerMasterSensor(coordinator, description, entry.data[CONF_HOST])
        for description in SENSORS
    )


class PowerMasterSensor(CoordinatorEntity[PowerMasterCoordinator], SensorEntity):
    """One PowerMaster+ value."""

    entity_description: PMSensorDescription

    def __init__(
        self,
        coordinator: PowerMasterCoordinator,
        description: PMSensorDescription,
        host: str,
    ) -> None:
        super().__init__(coordinator)
        self._description = description
        self.entity_description = description
        # Device "PowerMaster" + entity name "Input voltage" yields the entity ID
        # sensor.powermaster_input_voltage, as the YAML setup did before.
        self._attr_has_entity_name = True
        self._attr_name = description.name
        self._attr_unique_id = f"powermaster_{host}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, host)},
            manufacturer="PowerWalker",
            name="PowerMaster",
        )

    @property
    def native_value(self) -> Any:
        data = self.coordinator.data
        if data is None:
            return None
        value = self._description.value_fn(data)
        if self._description.numeric:
            return _number(value)
        return value
