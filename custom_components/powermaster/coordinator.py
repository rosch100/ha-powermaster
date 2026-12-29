"""Data update coordinator for PowerMaster+."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import asdict
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .client import (
    PowerMasterAuthError,
    PowerMasterClient,
    PowerMasterError,
    PowerMasterSelftestFailed,
)
from .const import (
    BATTERY_TEST_POLL_ATTEMPTS,
    BATTERY_TEST_POLL_SECONDS,
    CONF_AUTO_APPLY_SHUTDOWN_SETTINGS,
    CONF_ENABLE_SCHEDULED_SELFTEST,
    CONF_SELFTEST_INTERVAL_DAYS,
    CONF_TURN_OFF_UPS,
    DOMAIN,
    SCAN_INTERVAL,
    SELFTEST_RETRY_SECONDS,
    options_with_defaults,
)
from .diagnostic_actions import (
    alarm_test_recorded_at,
    diagnostic_actions_store,
    empty_diagnostic_actions_state,
)
from .os_shutdown_measure import (
    async_complete_guided_if_pending,
    async_load_measurement_state,
    async_mark_guided_pending,
    async_progress_ping_measurement,
    async_start_ping_measurement,
    async_try_record_from_host_logs,
    ensure_guided_measurement_available,
    measurement_sensor_values,
    os_shutdown_store,
)
from .os_shutdown_measurement import empty_measurement_state
from .selftest import (
    battery_test_failed,
    battery_test_result_label,
    battery_test_succeeded,
    empty_selftest_state,
    on_mains,
    outcome_from_readings,
    selftest_due,
    selftest_store,
)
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
        self._selftest_store = selftest_store(hass, entry.entry_id)
        self._selftest_state: dict[str, Any] | None = None
        self._actions_store = diagnostic_actions_store(hass, entry.entry_id)
        self._actions_state: dict[str, Any] | None = None
        self._os_shutdown_store = os_shutdown_store(hass, entry.entry_id)
        self._os_shutdown_state: dict[str, Any] | None = None
        self._os_shutdown_logs_checked = False
        # One measurement update at a time: poll and start share this lock.
        self._os_shutdown_lock = asyncio.Lock()
        # One self test at a time: the scheduled test and the service share this lock.
        self._selftest_lock = asyncio.Lock()
        self._next_selftest = 0.0

    async def _async_load_selftest_state(self) -> dict[str, Any]:
        """Load the self-test record; a new entry starts its first interval now.

        The first scheduled test therefore runs one interval after setup, never
        directly after installation. Missing due_from on a legacy empty store is
        filled once so scheduling has an anchor.
        """
        if self._selftest_state is None:
            stored = await self._selftest_store.async_load()
            if not isinstance(stored, dict):
                stored = empty_selftest_state()
                stored["due_from"] = dt_util.utcnow().isoformat()
                await self._selftest_store.async_save(stored)
            elif stored.get("due_from") is None and stored.get("last_test") is None:
                stored = {**stored, "due_from": dt_util.utcnow().isoformat()}
                await self._selftest_store.async_save(stored)
            self._selftest_state = stored
        return self._selftest_state

    async def _async_load_actions_state(self) -> dict[str, Any]:
        if self._actions_state is None:
            stored = await self._actions_store.async_load()
            self._actions_state = (
                stored if isinstance(stored, dict) else empty_diagnostic_actions_state()
            )
        return self._actions_state

    async def async_record_selftest_from_data(self, data: dict[str, Any]) -> bool:
        """Persist a finished self-test outcome (success or failure).

        Returns True when the store was updated.
        """
        outcome = outcome_from_readings(data)
        if outcome is None:
            return False
        state = await self._async_load_selftest_state()
        # Same finished outcome (including date=None) must not rewrite the store every poll.
        if (
            outcome.get("source_date") == state.get("source_date")
            and outcome.get("result") == state.get("result")
            and outcome.get("diagnostics_test_result")
            == state.get("diagnostics_test_result")
            and outcome.get("runtime_seconds", state.get("runtime_seconds"))
            == state.get("runtime_seconds")
            and outcome.get("capacity_percent", state.get("capacity_percent"))
            == state.get("capacity_percent")
        ):
            return False
        # Failure outcomes clear runtime/capacity; success overwrites them.
        merged = {**state, **outcome}
        self._selftest_state = merged
        await self._selftest_store.async_save(merged)
        if "runtime_seconds" in outcome:
            _LOGGER.info(
                "PowerMaster+ battery self-test runtime recorded: %s s at %s %%",
                outcome["runtime_seconds"],
                outcome.get("capacity_percent"),
            )
        else:
            _LOGGER.info(
                "PowerMaster+ battery self-test result recorded: %s",
                outcome.get("diagnostics_test_result") or outcome.get("result"),
            )
        return True

    async def async_record_alarm_test(self) -> None:
        """Remember that an alarm test was started successfully."""
        state = await self._async_load_actions_state()
        state["last_alarm_test"] = alarm_test_recorded_at()
        await self._actions_store.async_save(state)

    async def async_record_command_test(self, result: str) -> None:
        """Remember the command-file test API result."""
        state = await self._async_load_actions_state()
        state["last_command_test"] = alarm_test_recorded_at()
        state["last_command_test_result"] = result
        await self._actions_store.async_save(state)

    async def async_run_selftest(self) -> None:
        """Run the battery self-test now (service/button).

        Raises PowerMasterError when the test cannot be started or finishes failed.
        """
        async with self._selftest_lock:
            await self._async_run_selftest_locked()

    async def _async_run_selftest_locked(self) -> None:
        """Start the battery test, wait until it finishes, and record the outcome."""
        await self.client.async_start_battery_test()
        for _ in range(BATTERY_TEST_POLL_ATTEMPTS):
            status = await self.client.async_get_battery_test()
            if not status.get("processing"):
                break
            await asyncio.sleep(BATTERY_TEST_POLL_SECONDS)
        else:
            raise PowerMasterError(
                "Battery test is still running; the runtime will be recorded when "
                "PowerMaster+ finishes the test"
            )
        readings = await self.client.get_data()
        readings["battery_test"] = status
        await self.async_record_selftest_from_data(readings)
        # Only raise on an explicit finished failure / finished non-success — not on
        # an idle NONE payload if processing cleared without a result yet.
        if battery_test_failed(status) or (
            not battery_test_succeeded(status)
            and outcome_from_readings(readings) is not None
        ):
            label = battery_test_result_label(
                {
                    "result": status.get("result"),
                    "diagnostics_test_result": status.get("diagnosticsTestResult"),
                }
            )
            raise PowerMasterSelftestFailed(
                f"Battery test finished with result: {label or status.get('result')}"
            )

    async def _async_scheduled_selftest(self, data: dict[str, Any]) -> None:
        """Run the self-test when the interval has passed, with mains power present.

        A failed start/connection is tried again after SELFTEST_RETRY_SECONDS.
        Scheduled runs are opt-in (enable_scheduled_selftest); manual service/button
        still call async_run_selftest directly.
        """
        options = options_with_defaults(self.config_entry.options)
        if not options[CONF_ENABLE_SCHEDULED_SELFTEST]:
            return
        state = await self._async_load_selftest_state()
        interval = timedelta(days=options[CONF_SELFTEST_INTERVAL_DAYS])
        if not selftest_due(state, interval):
            return
        if time.monotonic() < self._next_selftest:
            return
        if not on_mains(data):
            _LOGGER.debug("PowerMaster+ battery self test postponed: no mains power")
            return
        async with self._selftest_lock:
            # A service call may have run the test while this poll waited for the lock.
            state = await self._async_load_selftest_state()
            if not selftest_due(state, interval):
                return
            try:
                await self._async_run_selftest_locked()
            except PowerMasterSelftestFailed as err:
                # The test completed; sensors show the device failure — do not retry.
                self._problems.clear("selftest")
                _LOGGER.warning("PowerMaster+ scheduled battery self test: %s", err)
            except PowerMasterError as err:
                self._next_selftest = time.monotonic() + SELFTEST_RETRY_SECONDS
                self._problems.report(
                    "selftest",
                    f"PowerMaster+ battery self test failed ({err}); "
                    f"retrying in {SELFTEST_RETRY_SECONDS // 60} minutes",
                )
            else:
                self._problems.clear("selftest")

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

        await self.async_record_selftest_from_data(data)
        data["selftest"] = await self._async_load_selftest_state()
        data["diagnostic_actions"] = await self._async_load_actions_state()
        try:
            measurement = await self._async_refresh_os_shutdown_measurement()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("OS shutdown measurement refresh failed: %s", err)
            measurement = self._os_shutdown_state or empty_measurement_state()
        data.update(measurement_sensor_values(measurement))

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
        await self._async_scheduled_selftest(data)
        # Reload store into coordinator data after a scheduled run may have updated it.
        data["selftest"] = await self._async_load_selftest_state()
        return data

    async def _async_keep_shutdown_settings_current(self, data: dict[str, Any]) -> None:
        """Write recommended shutdown settings when automatic apply is enabled and values differ.

        Every poll recalculates from the fresh readings. A failed write never fails the
        poll; it is logged, and the next attempt waits longer after each failure.
        """
        options = options_with_defaults(self.config_entry.options)
        if not options[CONF_AUTO_APPLY_SHUTDOWN_SETTINGS]:
            return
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

    async def _async_load_os_shutdown_state(self) -> dict[str, Any]:
        if self._os_shutdown_state is None:
            self._os_shutdown_state = await async_load_measurement_state(
                self._os_shutdown_store
            )
        return self._os_shutdown_state

    async def _async_refresh_os_shutdown_measurement(self) -> dict[str, Any]:
        """Load measurement; on HassOS try host logs once or when a guided run is pending."""
        async with self._os_shutdown_lock:
            state = await self._async_load_os_shutdown_state()
            if state.get("pending") and state.get("ping_target"):
                state = await async_progress_ping_measurement(
                    self._os_shutdown_store, state
                )
                self._os_shutdown_state = state
                return state
            state = await async_complete_guided_if_pending(
                self.hass,
                self._os_shutdown_store,
                state,
                source="custom.powermaster",
            )
            self._os_shutdown_state = state
            if state.get("seconds") is not None and not state.get("pending"):
                return state
            if self._os_shutdown_logs_checked and not state.get("pending"):
                return state
            updated = await async_try_record_from_host_logs(
                self.hass,
                self._os_shutdown_store,
                state,
                source="custom.powermaster",
            )
            self._os_shutdown_logs_checked = True
            self._os_shutdown_state = updated
            return updated

    async def async_start_os_shutdown_measurement(
        self, *, ping_target: str | None = None
    ) -> None:
        """Start a guided measurement or arm a ping observer (progressed on polls)."""
        async with self._os_shutdown_lock:
            state = await self._async_load_os_shutdown_state()
            if ping_target:
                self._os_shutdown_state = await async_start_ping_measurement(
                    self._os_shutdown_store, state, ping_target
                )
                return
            ensure_guided_measurement_available(self.hass)
            self._os_shutdown_state = await async_mark_guided_pending(
                self._os_shutdown_store, state
            )
            self._os_shutdown_logs_checked = False
