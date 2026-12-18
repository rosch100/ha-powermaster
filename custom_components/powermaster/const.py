"""Constants for the PowerMaster+ integration."""

from datetime import timedelta
from typing import Any

DOMAIN = "powermaster"
DEFAULT_PORT = 3052
SCAN_INTERVAL = timedelta(seconds=60)

# Duration options and number entities store seconds; the UI shows minutes.
SECONDS_PER_MINUTE = 60

# Options for the automatic shutdown settings (all can be changed by the user).
CONF_SAFETY_MARGIN = "safety_margin_seconds"
CONF_ASSUMED_OS_SHUTDOWN = "assumed_os_shutdown_seconds"
CONF_TURN_OFF_UPS = "turn_off_ups_after_os_shutdown"
CONF_COMMAND_FILE = "command_file"
CONF_SELFTEST_INTERVAL_DAYS = "selftest_interval_days"
CONF_ENABLE_SCHEDULED_SELFTEST = "enable_scheduled_selftest"
CONF_AUTO_APPLY_SHUTDOWN_SETTINGS = "auto_apply_shutdown_settings"
CONF_PING_TARGET = "os_shutdown_ping_target"

DEFAULT_SAFETY_MARGIN = 180
DEFAULT_ASSUMED_OS_SHUTDOWN = 180
OS_SHUTDOWN_MEASURED = "measured"
DEFAULT_TURN_OFF_UPS = True
# "default" is the only command script the PowerMaster+ offers in its event settings.
DEFAULT_COMMAND_FILE = "default"
# The battery self test runs this often (days); the user can change it in the options.
DEFAULT_SELFTEST_INTERVAL_DAYS = 30
MIN_SELFTEST_INTERVAL_DAYS = 1
MAX_SELFTEST_INTERVAL_DAYS = 365
# Scheduled battery self tests are opt-in; manual service/button stay available.
DEFAULT_ENABLE_SCHEDULED_SELFTEST = False
DEFAULT_AUTO_APPLY_SHUTDOWN_SETTINGS = False
DEFAULT_PING_TARGET = ""

DEFAULT_OPTIONS: dict[str, Any] = {
    CONF_SAFETY_MARGIN: DEFAULT_SAFETY_MARGIN,
    CONF_ASSUMED_OS_SHUTDOWN: DEFAULT_ASSUMED_OS_SHUTDOWN,
    CONF_TURN_OFF_UPS: DEFAULT_TURN_OFF_UPS,
    CONF_COMMAND_FILE: DEFAULT_COMMAND_FILE,
    CONF_SELFTEST_INTERVAL_DAYS: DEFAULT_SELFTEST_INTERVAL_DAYS,
    CONF_ENABLE_SCHEDULED_SELFTEST: DEFAULT_ENABLE_SCHEDULED_SELFTEST,
    CONF_AUTO_APPLY_SHUTDOWN_SETTINGS: DEFAULT_AUTO_APPLY_SHUTDOWN_SETTINGS,
    CONF_PING_TARGET: DEFAULT_PING_TARGET,
}

# A failed scheduled self test is tried again after this long (seconds).
SELFTEST_RETRY_SECONDS = 3600

SERVICE_APPLY_RECOMMENDED = "apply_recommended_shutdown_settings"
SERVICE_RUN_COMMAND_TEST = "run_command_test"
SERVICE_START_BATTERY_TEST = "start_battery_test"
SERVICE_START_ALARM_TEST = "start_alarm_test"
SERVICE_START_RUNTIME_ESTIMATION = "start_runtime_estimation"
SERVICE_STOP_RUNTIME_ESTIMATION = "stop_runtime_estimation"
SERVICE_START_OS_SHUTDOWN_MEASUREMENT = "start_os_shutdown_measurement"
SERVICE_REPORT_TESTED_DEVICE = "report_tested_device"

# Polling after a battery self-test until PowerMaster+ leaves the processing state.
BATTERY_TEST_POLL_SECONDS = 5
BATTERY_TEST_POLL_ATTEMPTS = 60


def options_with_defaults(options: Any) -> dict[str, Any]:
    """Return the options of an entry, with the default for every option not set yet."""
    return {**DEFAULT_OPTIONS, **options}
