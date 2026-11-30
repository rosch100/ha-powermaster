"""Data update coordinator for PowerMaster+."""

from __future__ import annotations

import logging
from dataclasses import asdict
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import PowerMasterAuthError, PowerMasterClient, PowerMasterError
from .const import DOMAIN, SCAN_INTERVAL, options_with_defaults
from .shutdown_recommendation import Recommendation, recommendation

_LOGGER = logging.getLogger(__name__)


class PowerMasterCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls all PowerMaster+ endpoints once per interval."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: PowerMasterClient,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            data = await self.client.get_data()
        except PowerMasterAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except PowerMasterError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from err
        try:
            result = recommendation(
                data, options_with_defaults(self.config_entry.options)
            )
        except (KeyError, TypeError, ValueError) as err:
            # The readings still work; only the calculation cannot use them.
            _LOGGER.warning("PowerMaster+ data has an unexpected layout: %s", err)
            result = Recommendation(
                shutdown_time=None,
                battery_reserve=None,
                problem="PowerMaster+ data is incomplete; the recommendation is unavailable",
            )
        data["recommendation"] = asdict(result)
        return data
