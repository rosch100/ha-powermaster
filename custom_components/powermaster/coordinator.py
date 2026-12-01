"""Data update coordinator for PowerMaster+."""

from __future__ import annotations

import logging
import time
from dataclasses import asdict
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import PowerMasterAuthError, PowerMasterClient, PowerMasterError
from .const import CONF_TURN_OFF_UPS, DOMAIN, SCAN_INTERVAL, options_with_defaults
from .shutdown_calibration import ProblemLog, RetryBackoff
from .shutdown_recommendation import Recommendation, recommendation
from .shutdown_settings import ShutdownValues, check_stored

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
        self._write_backoff = RetryBackoff(clock=lambda: time.monotonic())
        self._problems = ProblemLog(_LOGGER)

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
        await self._async_keep_shutdown_settings_current(data)
        return data

    async def _async_keep_shutdown_settings_current(self, data: dict[str, Any]) -> None:
        """Write the recommended shutdown settings when PowerMaster+ differs from them.

        Every poll recalculates from the fresh readings. A failed write never fails the
        poll; it is logged, and the next attempt waits longer after each failure.
        """
        recommendation_data = data["recommendation"]
        if recommendation_data["problem"] is not None:
            self._problems.report("calculation", recommendation_data["problem"])
            return
        self._problems.clear("calculation")
        stored = data["shutdown"]
        if not isinstance(stored, dict):
            self._problems.report(
                "shutdown_settings",
                "PowerMaster+ returned the shutdown settings in an unexpected format",
            )
            return
        self._problems.clear("shutdown_settings")
        options = options_with_defaults(self.config_entry.options)
        values = ShutdownValues(
            shutdown_time_seconds=recommendation_data["shutdown_time"],
            turn_off_ups=options[CONF_TURN_OFF_UPS],
        )
        if not check_stored(stored, values):
            self._write_backoff.reset()
            self._problems.clear("write")
            return
        if not self._write_backoff.ready():
            return
        try:
            await self.client.async_apply_shutdown_settings(values)
        except PowerMasterError as err:
            delay = self._write_backoff.record_failure()
            self._problems.report(
                "write",
                f"PowerMaster+ did not take the shutdown settings ({err}); "
                f"retrying in {delay} s",
            )
            return
        self._write_backoff.reset()
        self._problems.clear("write")
        _LOGGER.info(
            "PowerMaster+ shutdown settings updated: shutdown time %s s, switch off UPS %s",
            values.shutdown_time_seconds,
            values.turn_off_ups,
        )
