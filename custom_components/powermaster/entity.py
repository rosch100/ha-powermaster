"""Base entity shared by all PowerMaster+ entities."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import PowerMasterCoordinator


def battery_present(data: dict[str, Any]) -> bool:
    """True when the UPS reports a battery (not 'Not Present')."""
    return data["status"]["battery"]["stateText"] != "Not Present"


class PowerMasterEntity(CoordinatorEntity[PowerMasterCoordinator]):
    """Entity of one PowerMaster+ device, updated by the coordinator."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: PowerMasterCoordinator,
        *,
        unique_id: str,
        device_info: DeviceInfo,
        requires_battery: bool,
    ) -> None:
        super().__init__(coordinator)
        self._requires_battery = requires_battery
        self._attr_unique_id = unique_id
        self._attr_device_info = device_info

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        data = self.coordinator.data
        if data is None:
            return False
        if self._requires_battery:
            return battery_present(data)
        return True
