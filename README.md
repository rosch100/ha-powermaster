# PowerMaster+ for Home Assistant

Sensors, diagnostic actions and optional automatic shutdown configuration for PowerWalker UPS devices managed by **PowerMaster+ Local**.
The integration logs in to the local PowerMaster+ web service the same way the
web UI does and reads the UPS status every 60 seconds.

> German version: [README.de.md](README.de.md)

## Sensors

Names follow the Home Assistant NUT integration where a value has an equivalent there. Entity IDs are built from the device name and the English sensor name, for example `sensor.powermaster_500r_input_status_mains`.

Enabled by default: live UPS status, energy, battery reserve, and the shutdown Soll/UPS pair. Frequencies and output voltage are disabled. Device settings and diagnostics use the diagnostic category (Home Assistant does not allow sensors in Configuration).

**Shutdown times (not the same thing):**

| Role | Entity | Category |
|---|---|---|
| Input (how long the OS needs) | Assumed OS shutdown duration + Safety margin | Configuration |
| Target written to the UPS | Required shutdown time (target) | Diagnostic |
| Value stored on the UPS | Required shutdown time (UPS) | Diagnostic |

| Sensor | Unit | Category | Default |
|---|---|---|---|
| UPS status | text | – | enabled |
| Input voltage | V | – | enabled |
| Input status (mains) | text | – | enabled |
| Output load | % | – | enabled |
| Output status | text | – | enabled |
| Battery charge | % | – | enabled |
| Remaining battery runtime | s (UI often min) | – | enabled |
| Battery condition | text | – | enabled |
| Estimated runtime until low battery | s (UI often min) | – | enabled |
| Total energy use | kWh | – | enabled |
| Input frequency | Hz | – | disabled |
| Output voltage | V | – | disabled |
| Output frequency | Hz | – | disabled |
| Battery voltage | V | – | disabled |
| Required shutdown time (target) | s (UI often min) | Diagnostic | enabled |
| Required shutdown time (UPS) | s (UI often min) | Diagnostic | enabled |
| Low battery threshold (UPS) | % | Diagnostic | enabled |
| High / low transfer voltage (UPS) | V | Diagnostic | disabled |
| Nominal output voltage (UPS) | V | Diagnostic | disabled |
| Frequency mode (UPS) | text | Diagnostic | disabled |
| Battery self test interval (UPS) | s (UI often days) | Diagnostic | disabled |
| Battery replaced on / Next battery replacement | text | Diagnostic | disabled |
| Total CO2 emissions | kg | Diagnostic | disabled |
| Last event / Warning count | text / count | Diagnostic | disabled |
| Battery self-test result / date / runtime after test | text / text / s | Diagnostic | enabled |
| Calibrated runtime | s (UI often min) | Diagnostic | enabled |
| Calibration date and result | text | Diagnostic | enabled |
| Runtime estimation status | text (`idle` / `running`) | Diagnostic | enabled |
| Last alarm test / last command file test (+ result) | timestamp / text | Diagnostic | enabled |
| Connected / shutdown-protected equipment count | count (integer) | Diagnostic | enabled |
| Connected equipment list | text | Diagnostic | disabled |
| Shutdown-protected equipment list | text | Diagnostic | enabled |
| Scheduled shutdown count | count (integer) | Diagnostic | enabled |
| Active scheduled shutdown count | count (integer) | Diagnostic | disabled |
| Next scheduled shutdown | timestamp | Diagnostic | enabled |
| Next scheduled power restore / schedule list | timestamp / text | Diagnostic | disabled |

Other entities (not in the sensor table):

| Entity | Category | Default |
|---|---|---|
| Buttons: Start battery test, Start alarm test, Start / Stop runtime estimation | Diagnostic | enabled |
| Button: Run command file test | Configuration | enabled |
| Button: Start OS shutdown measurement | Configuration | enabled |
| Switch: Switch off the UPS after the OS shutdown | Configuration | enabled |
| Switch: Run scheduled battery self tests | Configuration | enabled |
| Switch: Scheduled shutdown active (…) (one per schedule) | Configuration | enabled |
| Number: Safety margin | Configuration | enabled |
| Number: Battery self test interval | Configuration | enabled |
| Select: Assumed OS shutdown duration | Configuration | enabled |

Duration sensors keep their native unit in seconds (or days for the self-test interval). Home Assistant may show them in minutes or days via `suggested_unit_of_measurement`.

Terms of the status values:

- **UPS status**: the overall state of the UPS, as the device reports it.
- **Input status (mains)**: the state of the power supply at the UPS input, that is the mains. Normally it reads "Normal". Any other value shows a deviation on the mains.
- **Output status**: the state of the output that the connected devices use.
- **Battery condition**: the battery state as the device reports it. Without an installed battery the device reports "Not Present".
- **Calibrated runtime**: the runtime from the last calibration. It is a measurement, not an estimate for the current charge level.
- **Diagnostic results**: after **Start battery test**, **Start alarm test**, **Start/Stop runtime estimation**, or **Run command file test**, the matching diagnostic sensors show the outcome (and a failed battery test raises an error in the UI). Existing installs keep previously disabled calibration sensors disabled until you enable them in the entity settings.

The device page shows the static UPS data: model (`500R`), rated power, and hardware version.

Writable on the UPS from Home Assistant: the two automatic shutdown settings, each schedule’s `active` flag, and the diagnostic/command-test actions below. Equipment add/edit and other UPS settings stay in the PowerMaster+ UI; the integration only reads them.

## Setup

1. Open **Settings → Devices & services → Add integration** and choose **PowerMaster+**.
2. Enter the host (hostname, IP, or PowerMaster+ URL — scheme/path are stripped), the port (`3052`), and the username and password of a PowerMaster+ administrator account.

If the login fails later (for example after a password change), Home Assistant asks for the new password. Port, username and password can be changed later with **Reconfigure** on the entry.


## Requirements

- Home Assistant 2026.12.0 or newer
- PowerMaster+ Local reachable from Home Assistant (default port `3052`)
- A PowerMaster+ user account (the `admin` account works; the web UI has no separate read-only user)

## Installation

1. In HACS, search for **PowerMaster+** and install it from the default catalog.
2. Restart Home Assistant.
3. Add the integration under **Settings → Devices & services** as described in [Setup](#setup).

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=powermaster)

If the integration is not listed yet (or you prefer a pin to this repo), add this repository as a custom repository in HACS (category: Integration), then install **PowerMaster+** and restart.

## Security notes

- The password is stored in the Home Assistant config entry, like other integration credentials. It is never logged.
- PowerMaster+ offers no read-only account. Use a strong password and do not reuse it.
- Communication is plain HTTP inside the local network, as provided by PowerMaster+.

## Automatic shutdown settings

The integration calculates the shutdown time from the assumed time for the operating system to shut down and the safety margin (options). The time is rounded up to the next PowerMaster+ choice.

- **Required shutdown time (target)** (sensor): `assumed OS duration + safety margin`, rounded to a PowerMaster+ step. Same setting name as on the UPS; with automatic apply enabled, differing UPS values are written.
- **Estimated runtime until low battery** (sensor): runtime that is expected to remain when the battery is critically low. Prefers the last **runtime estimation** (calibration). If none exists yet, uses the remaining runtime recorded after a successful **battery self-test**. PowerMaster+ starts the OS shutdown at this stage at the latest (event "Battery capacity is critically low"). The estimate assumes that the runtime falls linearly with the charge level. The actual reserve can be shorter.
- **Automatic write**: off by default. Enable **Write calculated shutdown settings automatically** in the options if you want the integration to write when PowerMaster+ differs from the recommendation. Then every update (and option changes) can apply the calculated shutdown time and "Switch off the UPS after the OS shutdown". It writes nothing while the calculation reports a problem (for example no battery, or neither calibration nor self-test runtime). If PowerMaster+ refuses the write, the integration logs the problem and tries again after a wait of 30 s, which doubles with each failure up to 600 s.
- **Connected Equipment** (UPS SETTING): sensors for how many loads are registered and how many are shutdown-protected (PowerMaster+ Local host and/or Remote). Empty outlet slots are ignored. The protected-equipment list and the count sensors expose each load’s name, address, outlet and bank as attributes. Add/edit equipment in the PowerMaster+ UI; the outlet assignment must match the physical plug so Remotes on NCL outlets shut down before those outlets go dark. Graceful OS shutdown is handled by PowerMaster+ Local/Remote itself—no Home Assistant scripts or extra command files are required for that path (command files remain optional for custom apps only). To correlate a protected load with another HA integration (for example Glances on the same host), match on the PowerMaster+ device name and/or the Local host IP from the integration config: Remote agents often show a LAN IP in `address`, while the Local agent itself may report a link-local address even though monitoring (Glances, etc.) uses the LAN IP of that host.
- **Scheduled Shutdown** (UPS SETTING): sensors for schedule counts and the next shutdown/restore time. Each schedule gets a configuration switch **Scheduled shutdown active (…)**. An active schedule shuts down Local (and Remotes), then turns off the UPS output or an NCL bank; optional restore turns power back on.

## Actions

All actions take the config entry (`entry_id`). Call them under **Developer tools → Actions** or from automations. Except where noted, only administrators can call these services. Matching buttons on the device are available to anyone who may control the PowerMaster+ entities.

| Action | Effect |
|---|---|
| `powermaster.apply_recommended_shutdown_settings` | Writes the calculated shutdown time and “Switch off the UPS after the OS shutdown”, reads them back, refreshes first. Writes nothing when the reserve is too short or no runtime reference exists (run a runtime estimation or battery test first). If the write cannot be verified, the service reports that; check the PowerMaster+ web UI. |
| `powermaster.start_os_shutdown_measurement` | On Home Assistant OS, starts a guided measurement from timestamped previous-boot host logs. Without Supervisor, set a ping target; the ping runs until the target is unreachable. Button: **Start OS shutdown measurement**. |
| `powermaster.run_command_test` | Runs the command file from the options once. The file can shut the host down. The button **Run command file test** does the same for entity-control users. |
| `powermaster.start_battery_test` | Starts the UPS battery self-test; after success the remaining runtime is stored for the shutdown reserve when no calibration exists yet. Button: **Start battery test**. Scheduled runs are opt-in (see Options). |
| `powermaster.start_alarm_test` | Starts the alarm/buzzer test. Button: **Start alarm test**. |
| `powermaster.start_runtime_estimation` | Starts runtime estimation (discharges under load until stopped or finished). Button: **Start runtime estimation**. |
| `powermaster.stop_runtime_estimation` | Stops a running runtime estimation. Button: **Stop runtime estimation**. |
| `powermaster.report_tested_device` | Creates a notification with a prefilled GitHub issue form for the supported-devices list. Nothing is uploaded automatically. Button: **Report tested device**. |

## Options

Open the entry and choose **Configure** to change the defaults of the automatic shutdown settings:

- **Write calculated shutdown settings automatically**: off by default. When enabled, differing calculated settings are written on each poll.
- **Safety margin (minutes)**: added to the assumed OS shutdown duration. Default: 3 min. Maximum: 30 min.
- **Assumed OS shutdown duration**: how long the OS needs to shut down (input for the target). Default: 3 min. Choices: **From measurement**, or 1–30 min (same steps as on the PowerMaster+ page). On Home Assistant OS the previous boot’s timestamped host logs are parsed via the Supervisor; otherwise set a ping target and use **Start OS shutdown measurement** (ping until unreachable — a lower bound only). A guided measurement cannot finish without Supervisor. The diagnostic sensor **Measured OS shutdown time** shows the stored value.
- **Switch off the UPS after the OS shutdown**: same setting as on the PowerMaster+ page. Default: on.
- **Command file**: the command file that the command file test service runs. Default: `default`.
- **Run scheduled battery self tests**: off by default. When enabled, the battery self-test runs automatically on the interval below (only while mains power is present).
- **Battery self test interval (days)**: used only when scheduled self tests are enabled. Default: 30 days (1–365).
- **Ping target for OS shutdown measurement**: optional host for the ping observer. Leave empty on Home Assistant OS for guided measurement from Supervisor host logs. Required without Supervisor.

The switches **Write calculated shutdown settings automatically**, **Switch off the UPS after the OS shutdown** and **Run scheduled battery self tests**, the numbers **Safety margin** and **Battery self test interval**, and the select **Assumed OS shutdown duration** are also configuration entities. **Command file** and **Ping target for OS shutdown measurement** are options-flow only (admin). A change reloads the integration and recalculates the required shutdown time (target).

## Limitations

- Writes the two shutdown settings on the UPS: when automatic apply is enabled and the device differs, or when you call the service `apply_recommended_shutdown_settings`. It writes its own options when you change the entities or the options. The command file test runs the configured command file. The diagnostic buttons/services start or stop battery test, alarm test and runtime estimation. **Start OS shutdown measurement** starts a guided or ping-based measurement. Each **Scheduled shutdown active** switch updates that schedule’s `active` flag in PowerMaster+. No other control commands (equipment add/edit stays in the PowerMaster+ UI).
- The login protocol is reverse-engineered from the PowerMaster+ web UI and may change with a PowerMaster+ update.

## Supported devices

<!-- supported-devices:start -->
UPS devices managed by **PowerMaster+ Local** (known agent versions: 1.2.3).

| Manufacturer | Model | Agent version | UPS firmware | Hardware | Result | Notes |
|---|---|---|---|---|---|---|
| PowerWalker | 500R | 1.2.3 | — | 1.0.2 | works | — |

Please report other working models with the **Tested device** issue template. New reports are merged into this list automatically.
<!-- supported-devices:end -->

**Not supported:** other UPS brands. For those, use the Home Assistant [NUT integration](https://www.home-assistant.io/integrations/nut/).


## Use cases

- Watch the mains input and the battery state of the UPS on a dashboard.
- Get a notification when the UPS switches to battery power or the battery charge runs low.
- Log energy use and CO2 emissions of the UPS.
- Keep an eye on the battery test period and the calibration result.
- Start a battery test or runtime estimation from Home Assistant, and enable or disable a Scheduled Shutdown without opening the PowerMaster+ UI.
- See which connected loads are shutdown-protected (list + attributes) before an NCL bank or UPS output turns off, and correlate those names/addresses with other host sensors (for example Glances).

## Automation examples

Notify on a mains failure (the input state is not `Normal`):

```yaml
alias: "PowerMaster: mains failure"
triggers:
  - trigger: template
    value_template: >-
      {{ states('sensor.powermaster_500r_input_status_mains')
         not in ['Normal', 'unavailable', 'unknown'] }}
actions:
  - action: notify.send_message
    target:
      entity_id: notify.my_device
    data:
      message: "Input status (mains): {{ states('sensor.powermaster_500r_input_status_mains') }}"
```

Notify when the battery charge is low (the sensor is unavailable without a battery):

```yaml
alias: "PowerMaster: battery low"
triggers:
  - trigger: numeric_state
    entity_id: sensor.powermaster_500r_battery_charge
    below: 25
actions:
  - action: notify.send_message
    target:
      entity_id: notify.my_device
    data:
      message: "UPS battery charge is below 25 percent."
```

Replace `notify.my_device` with your own notification target. The entity IDs above apply to the device `PowerMaster 500R`. Find the IDs of your device under **Settings → Devices & services → PowerMaster+ → Entities**.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| The entry shows *Login failed* or asks for re-authentication | The password was changed on the UPS. Enter the current password in the re-authentication dialog, or use **Reconfigure** on the entry. |
| *Cannot connect* | Check the host and port (`3052`). Open `http://<host>:3052/local/` in a browser from the Home Assistant host. |
| Battery entities are *unavailable* | The UPS reports *Not Present*: no battery is detected. Battery values are unavailable until a battery is detected. |
| Diagnostic sensors are missing | Most diagnostic sensors are disabled by default. Enable them under the entity settings. |
| Calculated shutdown / reserve stays unknown | No calibration and no successful battery self-test runtime yet. Run **Start runtime estimation** or **Start battery test**, then wait for a successful finish. |
| Integration fails to load after a manual file copy | Do not leave backup folders named `powermaster.bak-*` under `custom_components/`. Home Assistant treats the dotted name as a nested module. Keep backups outside that directory. |

To report a problem, download the diagnostics of the entry (**Settings → Devices & services → PowerMaster+ → Download diagnostics**). Credentials and personal data are redacted.

## Removal

1. Open **Settings → Devices & services**, select **PowerMaster+**.
2. Open the three-dot menu of the entry and select **Delete**.

Home Assistant removes the device and its entities. The PowerMaster+ device itself is not changed.

## Buy me a coffee

Like this integration? Feel free to buy me a coffee! ☕ Your support helps me continue working on cool features.

[![Buy Me A Coffee](https://img.buymeacoffee.com/button-api/?text=Buy%20me%20a%20coffee&emoji=&slug=rosch100&button_colour=FFDD00&font_colour=000000&font_family=Cookie&outline_colour=000000&coffee_colour=ffffff)](https://buymeacoffee.com/rosch100)

## License

Apache License 2.0, see [LICENSE](LICENSE).
