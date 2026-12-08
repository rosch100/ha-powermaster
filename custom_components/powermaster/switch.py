"""Switches: boolean options, and per-schedule Scheduled Shutdown active."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import CONF_HOST, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import PowerMasterConfigEntry
from .client import PowerMasterError
from .const import CONF_AUTO_APPLY_SHUTDOWN_SETTINGS, CONF_TURN_OFF_UPS
from .controls import PowerMasterOptionControl
from .coordinator import PowerMasterCoordinator
from .device import device_info
from .entity import PowerMasterEntity
from .schedules import schedule_list, schedule_type_name

# Option and schedule writes run one at a time on the shared client.
PARALLEL_UPDATES = 1


class _OptionSwitch(PowerMasterOptionControl, SwitchEntity):
    """Boolean option stored on the config entry."""

    @property
    def is_on(self) -> bool:
        return bool(self._current)

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._store(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._store(False)


class TurnOffUpsSwitch(_OptionSwitch):
    """Whether PowerMaster+ switches the UPS off after the OS shutdown."""


class AutoApplyShutdownSettingsSwitch(_OptionSwitch):
    """Write calculated shutdown settings automatically when the device differs."""


class ScheduleActiveSwitch(PowerMasterEntity, SwitchEntity):
    """Activates or deactivates one Scheduled Shutdown row in PowerMaster+."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "scheduled_shutdown_active"

    def __init__(
        self,
        coordinator: PowerMasterCoordinator,
        host: str,
        schedule_id: int,
        device_info: DeviceInfo,
    ) -> None:
        super().__init__(
            coordinator,
            unique_id=f"powermaster_{host}_schedule_{schedule_id}_active",
            device_info=device_info,
            requires_battery=False,
        )
        self._schedule_id = schedule_id
        self._attr_translation_placeholders = {
            "schedule": self._placeholder_label(self._schedule()),
        }

    def _schedule(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        if data is None:
            return None
        for item in schedule_list(data):
            if item.get("id") == self._schedule_id:
                return item
        return None

    @staticmethod
    def _placeholder_label(schedule: dict[str, Any] | None) -> str:
        if schedule is None:
            return "?"
        label = schedule_type_name(schedule) or "Schedule"
        description = str(schedule.get("description") or "").strip()
        if description:
            return f"{label}: {description}"
        return f"{label} #{schedule.get('id')}"

    def _refresh_schedule_placeholder(self) -> None:
        label = self._placeholder_label(self._schedule())
        current = (self._attr_translation_placeholders or {}).get("schedule")
        if current == label:
            return
        self._attr_translation_placeholders = {"schedule": label}
        # name depends on translation_placeholders; clear both caches.
        self.__dict__.pop("name", None)
        self.__dict__.pop("translation_placeholders", None)

    @callback
    def _handle_coordinator_update(self) -> None:
        self._refresh_schedule_placeholder()
        super()._handle_coordinator_update()

    @property
    def available(self) -> bool:
        return self._schedule() is not None and super().available

    @property
    def is_on(self) -> bool | None:
        schedule = self._schedule()
        if schedule is None:
            return None
        return bool(schedule.get("active"))

    async def _async_set_active(self, active: bool) -> None:
        schedule = self._schedule()
        if schedule is None:
            raise HomeAssistantError(
                "Scheduled shutdown no longer exists on PowerMaster+"
            )
        payload = {**schedule, "active": active}
        try:
            await self.coordinator.client.async_update_schedule(payload)
        except PowerMasterError as err:
            raise HomeAssistantError(
                f"Could not update scheduled shutdown: {err}"
            ) from err
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set_active(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set_active(False)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PowerMasterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the option switch and keep schedule-active switches in sync."""
    coordinator = entry.runtime_data
    host = entry.data[CONF_HOST]
    info: DeviceInfo = device_info(entry, coordinator.data["spec"])
    async_add_entities(
        [
            AutoApplyShutdownSettingsSwitch(
                entry,
                info,
                CONF_AUTO_APPLY_SHUTDOWN_SETTINGS,
                "auto_apply_shutdown_settings",
            ),
            TurnOffUpsSwitch(entry, info, CONF_TURN_OFF_UPS, "turn_off_ups"),
        ]
    )

    known_ids: set[int] = set()

    @callback
    def _sync_schedule_switches() -> None:
        current = {
            int(item["id"])
            for item in schedule_list(coordinator.data)
            if isinstance(item.get("id"), int)
        }
        new_ids = current - known_ids
        if new_ids:
            async_add_entities(
                [
                    ScheduleActiveSwitch(coordinator, host, schedule_id, info)
                    for schedule_id in sorted(new_ids)
                ]
            )
            known_ids.update(new_ids)

    _sync_schedule_switches()
    entry.async_on_unload(coordinator.async_add_listener(_sync_schedule_switches))
