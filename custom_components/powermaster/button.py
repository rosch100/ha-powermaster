"""Buttons: command test and UPS diagnostics (battery, alarm, runtime estimation)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PowerMasterConfigEntry
from .controls import IntegrationControl
from .coordinator import PowerMasterCoordinator
from .device import device_info
from .entity import PowerMasterEntity
from .services import (
    report_tested_device,
    run_command_test,
    start_alarm_test,
    start_battery_test,
    start_os_shutdown_measurement,
    start_runtime_estimation,
    stop_runtime_estimation,
)

# Each press runs one action; they run one at a time on the shared client lock.
PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class DiagnosticButtonDescription(ButtonEntityDescription):
    """One diagnostic start/stop action with availability from coordinator data."""

    press: Callable[[ConfigEntry[PowerMasterCoordinator]], Awaitable[None]]
    requires_battery: bool = False
    available_fn: Callable[[dict[str, Any]], bool]


DIAGNOSTIC_BUTTONS: tuple[DiagnosticButtonDescription, ...] = (
    DiagnosticButtonDescription(
        key="start_battery_test",
        translation_key="start_battery_test",
        entity_category=EntityCategory.DIAGNOSTIC,
        press=start_battery_test,
        requires_battery=True,
        available_fn=lambda d: (
            d["diagnostic_state"].get("communicationAvailable") is True
            and not d["battery_test"].get("initiateDisabled", False)
            and not d["battery_test"].get("processing", False)
        ),
    ),
    DiagnosticButtonDescription(
        key="start_alarm_test",
        translation_key="start_alarm_test",
        entity_category=EntityCategory.DIAGNOSTIC,
        press=start_alarm_test,
        available_fn=lambda d: (
            d["diagnostic_state"].get("buzzerSupported") is True
            and not d["alarm_test"].get("testDisabled", False)
        ),
    ),
    DiagnosticButtonDescription(
        key="start_runtime_estimation",
        translation_key="start_runtime_estimation",
        entity_category=EntityCategory.DIAGNOSTIC,
        press=start_runtime_estimation,
        requires_battery=True,
        available_fn=lambda d: (
            d["diagnostic_state"].get("calibrationSupported") is True
            and not d["calibration"].get("startDisabled", False)
            and not d["calibration"].get("processing", False)
        ),
    ),
    DiagnosticButtonDescription(
        key="stop_runtime_estimation",
        translation_key="stop_runtime_estimation",
        entity_category=EntityCategory.DIAGNOSTIC,
        press=stop_runtime_estimation,
        requires_battery=True,
        available_fn=lambda d: (
            d["diagnostic_state"].get("calibrationSupported") is True
            and d["calibration"].get("processing") is True
            and not d["calibration"].get("stopDisabled", False)
        ),
    ),
)


class RunCommandTestButton(IntegrationControl, ButtonEntity):
    """Runs the command script now; a script that shuts down the host really shuts it down."""

    async def async_press(self) -> None:
        await run_command_test(self._entry)


class StartOsShutdownMeasurementButton(IntegrationControl, ButtonEntity):
    """Starts a guided OS shutdown measurement (or ping when a target is set)."""

    async def async_press(self) -> None:
        await start_os_shutdown_measurement(self._entry)


class ReportTestedDeviceButton(IntegrationControl, ButtonEntity):
    """Opens a prefilled GitHub tested-device form via a persistent notification."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    async def async_press(self) -> None:
        await report_tested_device(self.hass, self._entry)


class DiagnosticButton(PowerMasterEntity, ButtonEntity):
    """Starts or stops one PowerMaster+ diagnostic action."""

    entity_description: DiagnosticButtonDescription

    def __init__(
        self,
        coordinator: PowerMasterCoordinator,
        entry: PowerMasterConfigEntry,
        description: DiagnosticButtonDescription,
        device_info: DeviceInfo,
    ) -> None:
        super().__init__(
            coordinator,
            unique_id=f"powermaster_{entry.data[CONF_HOST]}_{description.key}",
            device_info=device_info,
            requires_battery=description.requires_battery,
        )
        self.entity_description = description
        self._entry = entry

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        # PowerMasterEntity.available already requires coordinator.data.
        return self.entity_description.available_fn(self.coordinator.data)

    async def async_press(self) -> None:
        await self.entity_description.press(self._entry)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PowerMasterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the command-test and diagnostic buttons of the entry."""
    info: DeviceInfo = device_info(entry, entry.runtime_data.data["spec"])
    async_add_entities(
        [
            RunCommandTestButton(
                entry, info, "button_run_command_test", "run_command_test"
            ),
            StartOsShutdownMeasurementButton(
                entry,
                info,
                "button_start_os_shutdown_measurement",
                "start_os_shutdown_measurement",
            ),
            ReportTestedDeviceButton(
                entry,
                info,
                "button_report_tested_device",
                "report_tested_device",
            ),
            *(
                DiagnosticButton(entry.runtime_data, entry, description, info)
                for description in DIAGNOSTIC_BUTTONS
            ),
        ]
    )
