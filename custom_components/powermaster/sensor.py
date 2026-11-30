"""PowerMaster+ UPS sensors.

Logs in the same way as the PowerMaster+ web UI (AES-CBC challenge), then reads
rest/v1/ups/status once per interval.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
import logging
import random
import re
import string
from typing import Any

import aiohttp
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
import voluptuous as vol

from homeassistant.components.sensor import (
    PLATFORM_SCHEMA,
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    PERCENTAGE,
    UnitOfElectricPotential,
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
    """Login and status access for PowerMaster+."""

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

    async def get_status(self) -> dict[str, Any]:
        """Return rest/v1/ups/status, logging in again if the token expired."""
        for attempt in range(2):
            if self._auth is None:
                await self._login()
            async with self._session.get(
                f"{self._base}rest/v1/ups/status",
                headers={"Authorization": self._auth or ""},
            ) as resp:
                if resp.status in (401, 403) and attempt == 0:
                    self._auth = None
                    continue
                if resp.status != 200:
                    raise UpdateFailed(f"status request failed: HTTP {resp.status}")
                return await resp.json()
        raise UpdateFailed("status request failed after re-login")


@dataclass(frozen=True, kw_only=True)
class PMSensorDescription:
    key: str
    name: str
    value_fn: Callable[[dict[str, Any]], Any]
    native_unit: str | None = None
    device_class: SensorDeviceClass | None = None
    state_class: SensorStateClass | None = None
    numeric: bool = True


def _first(values: Any) -> Any:
    return values[0] if isinstance(values, list) and values else None


SENSORS: tuple[PMSensorDescription, ...] = (
    PMSensorDescription(
        key="input_voltage",
        name="Input voltage",
        value_fn=lambda d: _number(_first(d["input"]["voltages"])),
        native_unit=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="input_frequency",
        name="Input frequency",
        value_fn=lambda d: _number(_first(d["input"]["frequencies"])),
        native_unit=UnitOfFrequency.HERTZ,
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="output_voltage",
        name="Output voltage",
        value_fn=lambda d: _number(_first(d["output"]["voltages"])),
        native_unit=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="output_frequency",
        name="Output frequency",
        value_fn=lambda d: _number(_first(d["output"]["frequencies"])),
        native_unit=UnitOfFrequency.HERTZ,
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="output_load",
        name="Output load",
        value_fn=lambda d: _number(_first(d["output"]["loads"])),
        native_unit=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="battery_capacity",
        name="Battery capacity",
        value_fn=lambda d: _number(d["battery"]["capacity"]),
        native_unit=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="battery_voltage",
        name="Battery voltage",
        value_fn=lambda d: _number(d["battery"]["voltage"]),
        native_unit=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="battery_runtime",
        name="Battery runtime",
        value_fn=lambda d: d["battery"]["remainingRunTimeInSecs"],
        native_unit=UnitOfTime.SECONDS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    PMSensorDescription(
        key="battery_state",
        name="Battery state",
        value_fn=lambda d: d["battery"]["stateText"],
        numeric=False,
    ),
    PMSensorDescription(
        key="ups_state",
        name="UPS state",
        value_fn=lambda d: d["system"]["stateText"],
        numeric=False,
    ),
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
            return await client.get_status()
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
        self._attr_native_unit_of_measurement = description.native_unit
        self._attr_device_class = description.device_class
        self._attr_state_class = description.state_class

    @property
    def native_value(self) -> Any:
        data = self.coordinator.data
        if data is None:
            return None
        value = self._description.value_fn(data)
        if self._description.numeric:
            return _number(value)
        return value
