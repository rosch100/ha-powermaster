"""Admin services: shutdown settings, command test, and UPS diagnostics."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service

from .client import (
    PowerMasterError,
    PowerMasterUnverifiedError,
    validate_command_file_name,
)
from .const import (
    BATTERY_TEST_POLL_ATTEMPTS,
    BATTERY_TEST_POLL_SECONDS,
    CONF_COMMAND_FILE,
    CONF_PING_TARGET,
    CONF_TURN_OFF_UPS,
    DOMAIN,
    SERVICE_APPLY_RECOMMENDED,
    SERVICE_REPORT_TESTED_DEVICE,
    SERVICE_RUN_COMMAND_TEST,
    SERVICE_START_ALARM_TEST,
    SERVICE_START_BATTERY_TEST,
    SERVICE_START_OS_SHUTDOWN_MEASUREMENT,
    SERVICE_START_RUNTIME_ESTIMATION,
    SERVICE_STOP_RUNTIME_ESTIMATION,
    options_with_defaults,
)
from .coordinator import PowerMasterCoordinator
from .selftest import (
    battery_test_failed,
    battery_test_result_label,
    battery_test_succeeded,
    outcome_from_readings,
)
from .shutdown_settings import ShutdownValues
from .tested_device_report import publish_tested_device_report

ATTR_ENTRY_ID = "entry_id"

SERVICE_SCHEMA = vol.Schema({vol.Required(ATTR_ENTRY_ID): cv.string})


def build_shutdown_values(
    data: dict[str, Any], options: dict[str, Any]
) -> ShutdownValues:
    """Return the shutdown settings to write; refuse when the calculation reports a problem."""
    recommendation = data["recommendation"]
    if recommendation["problem"] is not None:
        raise ServiceValidationError(recommendation["problem"])
    return ShutdownValues(
        shutdown_time_seconds=recommendation["shutdown_time"],
        turn_off_ups=options[CONF_TURN_OFF_UPS],
    )


def _loaded_entry(
    hass: HomeAssistant, entry_id: str
) -> ConfigEntry[PowerMasterCoordinator]:
    """Return a loaded PowerMaster+ entry, or explain why there is none."""
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN:
        raise ServiceValidationError(f"No PowerMaster+ entry with id {entry_id}")
    if entry.state is not ConfigEntryState.LOADED:
        raise ServiceValidationError(f"PowerMaster+ entry {entry_id} is not loaded")
    return entry


async def _async_apply_shutdown_settings(
    hass: HomeAssistant, call: ServiceCall
) -> None:
    entry = _loaded_entry(hass, call.data[ATTR_ENTRY_ID])
    coordinator = entry.runtime_data
    # Calculate from fresh readings, not from data up to one update interval old.
    await coordinator.async_refresh()
    if not coordinator.last_update_success:
        raise HomeAssistantError("PowerMaster+ could not be read; nothing was changed")
    values = build_shutdown_values(
        coordinator.data, options_with_defaults(entry.options)
    )
    try:
        await coordinator.client.async_apply_shutdown_settings(values)
    except PowerMasterUnverifiedError as err:
        raise HomeAssistantError(
            "PowerMaster+ may have stored the settings, but they could not be verified; "
            f"check them in the web UI: {err}"
        ) from err
    except PowerMasterError as err:
        raise HomeAssistantError(
            f"PowerMaster+ did not accept the settings: {err}"
        ) from err
    finally:
        # Show what PowerMaster+ reports now, whether the write succeeded or not.
        await coordinator.async_request_refresh()


async def run_command_test(entry: ConfigEntry[PowerMasterCoordinator]) -> None:
    """Run the command script of the options once; shared by the service and the button."""
    coordinator = entry.runtime_data
    command_file = validate_command_file_name(
        options_with_defaults(entry.options)[CONF_COMMAND_FILE]
    )
    try:
        result = await coordinator.client.async_run_command_test(command_file)
        await coordinator.async_record_command_test(result)
    except PowerMasterError as err:
        raise HomeAssistantError(f"Command test failed: {err}") from err
    finally:
        await coordinator.async_request_refresh()


async def _run_diagnostic(
    entry: ConfigEntry[PowerMasterCoordinator],
    action: Callable[[], Awaitable[None]],
    failure_label: str,
) -> None:
    """Run one diagnostic client call and refresh the coordinator afterwards."""
    try:
        await action()
    except PowerMasterError as err:
        raise HomeAssistantError(f"{failure_label}: {err}") from err
    finally:
        await entry.runtime_data.async_request_refresh()


async def start_battery_test(entry: ConfigEntry[PowerMasterCoordinator]) -> None:
    """Start the battery self-test, wait until it finishes, and record the outcome."""
    coordinator = entry.runtime_data
    try:
        await coordinator.client.async_start_battery_test()
        for _ in range(BATTERY_TEST_POLL_ATTEMPTS):
            status = await coordinator.client.async_get_battery_test()
            if not status.get("processing"):
                break
            await asyncio.sleep(BATTERY_TEST_POLL_SECONDS)
        else:
            raise HomeAssistantError(
                "Battery test is still running; the runtime will be recorded when "
                "PowerMaster+ finishes the test"
            )
        readings = await coordinator.client.get_data()
        readings["battery_test"] = status
        await coordinator.async_record_selftest_from_data(readings)
        # Only toast on an explicit finished failure / finished non-success — not on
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
            raise HomeAssistantError(
                f"Battery test finished with result: {label or status.get('result')}"
            )
    except PowerMasterError as err:
        raise HomeAssistantError(f"Battery test failed: {err}") from err
    finally:
        await coordinator.async_request_refresh()


async def start_alarm_test(entry: ConfigEntry[PowerMasterCoordinator]) -> None:
    """Start the alarm/buzzer test; shared by the service and the button."""
    coordinator = entry.runtime_data

    async def _start() -> None:
        await coordinator.client.async_start_alarm_test()
        await coordinator.async_record_alarm_test()

    await _run_diagnostic(entry, _start, "Alarm test failed")


async def start_runtime_estimation(entry: ConfigEntry[PowerMasterCoordinator]) -> None:
    """Start runtime estimation; discharges the battery under load until stopped."""
    await _run_diagnostic(
        entry,
        entry.runtime_data.client.async_start_runtime_calibration,
        "Runtime estimation failed to start",
    )


async def stop_runtime_estimation(entry: ConfigEntry[PowerMasterCoordinator]) -> None:
    """Stop a running runtime estimation; shared by the service and the button."""
    await _run_diagnostic(
        entry,
        entry.runtime_data.client.async_stop_runtime_calibration,
        "Runtime estimation failed to stop",
    )


async def start_os_shutdown_measurement(
    entry: ConfigEntry[PowerMasterCoordinator],
) -> None:
    """Start guided OS shutdown measurement, or ping when a target is configured."""
    coordinator = entry.runtime_data
    ping_target = options_with_defaults(entry.options).get(CONF_PING_TARGET) or None
    if isinstance(ping_target, str):
        ping_target = ping_target.strip() or None
    try:
        await coordinator.async_start_os_shutdown_measurement(ping_target=ping_target)
    except ValueError as err:
        raise ServiceValidationError(str(err)) from err
    await coordinator.async_request_refresh()


async def report_tested_device(
    hass: HomeAssistant, entry: ConfigEntry[PowerMasterCoordinator]
) -> str:
    """Create a notification with a prefilled GitHub tested-device link."""
    coordinator = entry.runtime_data
    if not coordinator.data:
        raise ServiceValidationError(
            "UPS data is not available yet; wait for a successful update"
        )
    return await publish_tested_device_report(hass, entry.entry_id, coordinator.data)


def async_register_services(hass: HomeAssistant) -> None:
    """Register the PowerMaster+ services (once per Home Assistant start).

    Admin only: shutdown writes change host behaviour; the command test can shut the
    host down; diagnostics discharge or beep the UPS.
    """

    async def _apply(call: ServiceCall) -> None:
        await _async_apply_shutdown_settings(hass, call)

    async def _run_test(call: ServiceCall) -> None:
        await run_command_test(_loaded_entry(hass, call.data[ATTR_ENTRY_ID]))

    async def _battery(call: ServiceCall) -> None:
        await start_battery_test(_loaded_entry(hass, call.data[ATTR_ENTRY_ID]))

    async def _alarm(call: ServiceCall) -> None:
        await start_alarm_test(_loaded_entry(hass, call.data[ATTR_ENTRY_ID]))

    async def _start_runtime(call: ServiceCall) -> None:
        await start_runtime_estimation(_loaded_entry(hass, call.data[ATTR_ENTRY_ID]))

    async def _stop_runtime(call: ServiceCall) -> None:
        await stop_runtime_estimation(_loaded_entry(hass, call.data[ATTR_ENTRY_ID]))

    async def _start_measurement(call: ServiceCall) -> None:
        await start_os_shutdown_measurement(
            _loaded_entry(hass, call.data[ATTR_ENTRY_ID])
        )

    async def _report_tested_device(call: ServiceCall) -> None:
        await report_tested_device(hass, _loaded_entry(hass, call.data[ATTR_ENTRY_ID]))

    for service, handler in (
        (SERVICE_APPLY_RECOMMENDED, _apply),
        (SERVICE_RUN_COMMAND_TEST, _run_test),
        (SERVICE_START_BATTERY_TEST, _battery),
        (SERVICE_START_ALARM_TEST, _alarm),
        (SERVICE_START_RUNTIME_ESTIMATION, _start_runtime),
        (SERVICE_STOP_RUNTIME_ESTIMATION, _stop_runtime),
        (SERVICE_START_OS_SHUTDOWN_MEASUREMENT, _start_measurement),
        (SERVICE_REPORT_TESTED_DEVICE, _report_tested_device),
    ):
        async_register_admin_service(
            hass, DOMAIN, service, handler, schema=SERVICE_SCHEMA
        )
