"""PowerMaster+ UPS sensors.

Logs in the same way as the PowerMaster+ web UI (AES-CBC challenge), then reads
the read-only REST endpoints listed in ENDPOINTS once per interval.
"""

from __future__ import annotations

import logging
import random
import re
import string
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import aiohttp
import voluptuous as vol
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from homeassistant.components.sensor import (
    PLATFORM_SCHEMA,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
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
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(seconds=60)
ALPHABET = string.ascii_letters + string.digits

# Read-only endpoints. Keys are the names used inside the coordinator data.
ENDPOINTS: dict[str, str] = {
    "status": "rest/v1/ups/status",
    "spec": "rest/v1/ups/spec",
    "summary": "rest/v1/ups/summary",
    "configuration": "rest/v1/ups/configuration/all",
    "energy": "rest/v1/energyuse/metrics",
    "events": "rest/v1/eventlogs/report/recent",
    "calibration": "rest/v1/diagnostic/runtime_calibration",
}

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(
    {
        vol.Required(CONF_HOST): cv.string,
        vol.Optional(CONF_PORT, default=3052): cv.port,
        vol.Required(CONF_USERNAME): cv.string,
        vol.Required(CONF_PASSWORD): cv.string,
    }
)


def _aes_encrypt(text: str, key: str) -> str:
    """AES-CBC, key == iv, PKCS7, uppercase hex (matches the web UI)."""
    k = key.encode("utf-8")
    padder = padding.PKCS7(128).padder()
    data = padder.update(text.encode("utf-8")) + padder.finalize()
    encryptor = Cipher(algorithms.AES(k), modes.CBC(k)).encryptor()
    return (encryptor.update(data) + encryptor.finalize()).hex().upper()


def _aes_decrypt(hex_text: str, key: str) -> str:
    k = key.encode("utf-8")
    decryptor = Cipher(algorithms.AES(k), modes.CBC(k)).decryptor()
    padded = decryptor.update(bytes.fromhex(hex_text)) + decryptor.finalize()
    unpadder = padding.PKCS7(128).unpadder()
    return (unpadder.update(padded) + unpadder.finalize()).decode("utf-8")


def _number(value: Any) -> float | None:
    """Extract the first number from strings like '231.5 V' or '50.10 Hz'."""
    if value is None:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", str(value))
    return float(match.group()) if match else None


class PowerMasterClient:
    """Login and read access for PowerMaster+."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        base_url: str,
        username: str,
        password: str,
    ) -> None:
        self._session = session
        self._base = base_url
        self._username = username
        self._password = password
        self._auth: str | None = None

    async def _login(self) -> None:
        challenge = "".join(random.choice(ALPHABET) for _ in range(16))
        async with self._session.post(
            f"{self._base}rest/v1/assets/rnd",
            data=challenge,
            headers={"Content-Type": "text/plain"},
        ) as resp:
            if resp.status != 200:
                raise UpdateFailed(f"challenge request failed: HTTP {resp.status}")
            encrypted_key = (await resp.text()).strip()
        session_key = _aes_decrypt(encrypted_key, challenge)

        payload = {
            "userName": _aes_encrypt(self._username, session_key),
            "password": _aes_encrypt(self._password, session_key),
        }
        async with self._session.post(
            f"{self._base}rest/v1/login/verify",
            json=payload,
        ) as resp:
            if resp.status != 200:
                raise UpdateFailed(f"login failed: HTTP {resp.status}")
            auth = resp.headers.get("Authorization")
        if not auth:
            raise UpdateFailed("login returned no Authorization header")
        self._auth = auth

    async def _get(self, path: str) -> Any:
        """GET a JSON endpoint, logging in again if the token expired."""
        for attempt in range(2):
            if self._auth is None:
                await self._login()
            async with self._session.get(
                f"{self._base}{path}",
                headers={"Authorization": self._auth or ""},
            ) as resp:
                if resp.status in (401, 403) and attempt == 0:
                    self._auth = None
                    continue
                if resp.status != 200:
                    raise UpdateFailed(f"{path} failed: HTTP {resp.status}")
                return await resp.json()
        raise UpdateFailed(f"{path} failed after re-login")

    async def get_data(self) -> dict[str, Any]:
        """Return all endpoints in ENDPOINTS, keyed by their names."""
        return {name: await self._get(path) for name, path in ENDPOINTS.items()}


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
    base_url = f"http://{config[CONF_HOST]}:{config[CONF_PORT]}/local/"
    client = PowerMasterClient(
        async_get_clientsession(hass),
        base_url,
        config[CONF_USERNAME],
        config[CONF_PASSWORD],
    )

    async def _async_update() -> dict[str, Any]:
        try:
            return await client.get_data()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise UpdateFailed(f"PowerMaster+ not reachable: {err}") from err

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name="powermaster",
        update_method=_async_update,
        update_interval=SCAN_INTERVAL,
    )
    await coordinator.async_refresh()

    async_add_entities(
        PowerMasterSensor(coordinator, description, config[CONF_HOST])
        for description in SENSORS
    )


class PowerMasterSensor(CoordinatorEntity[DataUpdateCoordinator], SensorEntity):
    """One PowerMaster+ value."""

    entity_description: PMSensorDescription

    def __init__(
        self,
        coordinator: DataUpdateCoordinator,
        description: PMSensorDescription,
        host: str,
    ) -> None:
        super().__init__(coordinator)
        self._description = description
        self.entity_description = description
        self._attr_name = f"PowerMaster {description.name}"
        self._attr_unique_id = f"powermaster_{host}_{description.key}"

    @property
    def native_value(self) -> Any:
        data = self.coordinator.data
        if data is None:
            return None
        value = self._description.value_fn(data)
        if self._description.numeric:
            return _number(value)
        return value
