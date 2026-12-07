# PowerMaster+ for Home Assistant

Sensors for PowerWalker UPS devices managed by **PowerMaster+ Local**, plus an optional automatic configuration of the shutdown time.
The integration logs in to the local PowerMaster+ web service the same way the
web UI does and reads the UPS status every 60 seconds.

> German version: [README.de.md](README.de.md)

## Sensors

Names follow the Home Assistant NUT integration where a value has an equivalent there. Entity IDs are built from the device name and the English sensor name, for example `sensor.powermaster_500r_input_status_mains`.

Enabled by default: the state of the UPS, the mains and the battery, the remaining runtime, the output load, the energy use and the calculated shutdown values. Frequencies and the output voltage are disabled. Values marked "(device)" are in the diagnostic category, because Home Assistant does not allow sensors in the configuration category.

| Sensor | Unit | Category | Default |
|---|---|---|---|
| UPS status | text | – | enabled |
| Input voltage | V | – | enabled |
| Input status (mains) | text | – | enabled |
| Output load | % | – | enabled |
| Output status | text | – | enabled |
| Battery charge | % | – | enabled |
| Remaining battery runtime | s | – | enabled |
| Battery condition | text | – | enabled |
| Total energy use | kWh | – | enabled |
| Calculated shutdown time (target) | s | – | enabled |
| Estimated runtime until low battery | s | – | enabled |
| Input frequency | Hz | – | disabled |
| Output voltage | V | – | disabled |
| Output frequency | Hz | – | disabled |
| Battery voltage | V | – | disabled |
| Required shutdown time (device) | s | Diagnostic | enabled |
| Low battery threshold (device) | % | Diagnostic | enabled |
| High / low transfer voltage (device) | V | Diagnostic | disabled |
| Nominal output voltage (device) | V | Diagnostic | disabled |
| Frequency mode (device) | text | Diagnostic | disabled |
| Battery self test interval (device) | s | Diagnostic | disabled |
| Battery replaced on / Next battery replacement | text | Diagnostic | disabled |
| Total CO2 emissions | kg | Diagnostic | disabled |
| Last event / Warning count | text / count | Diagnostic | disabled |
| Calibrated runtime | s | Diagnostic | disabled |
| Calibration date and result | text | Diagnostic | disabled |
| Connected equipment / shutdown-protected | count | Diagnostic | enabled |
| Connected equipment list | text | Diagnostic | disabled |
| Scheduled / active scheduled shutdowns | count | Diagnostic | enabled |
| Next scheduled shutdown | timestamp | Diagnostic | enabled |
| Next scheduled power restore / schedule list | timestamp / text | Diagnostic | disabled |

Terms of the status values:

- **UPS status**: the overall state of the UPS, as the device reports it.
- **Input status (mains)**: the state of the power supply at the UPS input, that is the mains. Normally it reads "Normal". Any other value shows a deviation on the mains.
- **Output status**: the state of the output that the connected devices use.
- **Battery condition**: the battery state as the device reports it. Without an installed battery the device reports "Not Present".
- **Calibrated runtime**: the runtime from the last calibration. It is a measurement, not an estimate for the current charge level.

The device page shows the static UPS data: model (`500R`), rated power, and hardware version.

Not included: changing UPS settings except the two shutdown settings (see below). The integration only reads the other settings.

## Setup

1. Open **Settings → Devices & services → Add integration** and choose **PowerMaster+**.
2. Enter the host (for example `192.168.254.3`), the port (`3052`), and the username and password of a PowerMaster+ administrator account.

If the login fails later (for example after a password change), Home Assistant asks for the new password. Port, username and password can be changed later with **Reconfigure** on the entry.


## Requirements

- Home Assistant 2026.11.0 or newer
- PowerMaster+ Local reachable from Home Assistant (default port `3052`)
- A PowerMaster+ user account (the `admin` account works; the web UI has no separate read-only user)

## Installation

1. Add this repository as a custom repository in HACS (category: Integration).
2. Install **PowerMaster+** and restart Home Assistant.
3. Add the integration under **Settings → Devices & services** as described in [Setup](#setup).

## Security notes

- The password is stored in the Home Assistant config entry, like other integration credentials. It is never logged.
- PowerMaster+ offers no read-only account. Use a strong password and do not reuse it.
- Communication is plain HTTP inside the local network, as provided by PowerMaster+.

## Automatic shutdown settings

The integration calculates the shutdown time from the assumed time for the operating system to shut down and the safety margin (options). The time is rounded up to the next PowerMaster+ choice.

- **Calculated shutdown time (target)** (sensor): value that the integration calculates for the setting "Required shutdown time". It is not a measured value and not a setting you can change here. If the device differs, the integration writes it.
- **Estimated runtime until low battery** (sensor): runtime that is expected to remain when the battery is critically low. Prefers the last **runtime estimation** (calibration). If none exists yet, uses the remaining runtime recorded after a successful **battery self-test**. PowerMaster+ starts the OS shutdown at this stage at the latest (event "Battery capacity is critically low"). The estimate assumes that the runtime falls linearly with the charge level. The actual reserve can be shorter.
- **Automatic write**: at every update the integration compares the shutdown settings of PowerMaster+ with the recommendation and writes the calculated shutdown time and the option "Switch off the UPS after the OS shutdown" when they differ. It does this after a change of the options too. It writes nothing while the calculation reports a problem (for example no battery, or neither calibration nor self-test runtime). If PowerMaster+ refuses the write, the integration logs the problem and tries again after a wait of 30 s, which doubles with each failure up to 600 s.
- Service `apply_recommended_shutdown_settings`: writes the calculated shutdown time at once and the option "Switch off the UPS after the OS shutdown", reads the settings back to check that PowerMaster+ stored them, and refreshes the readings first. It writes nothing when the reserve is too short or no runtime reference exists. Run a runtime estimation or a battery test first. Only administrators can call it. If the settings were sent but cannot be read back, the service reports that the result is unverified; check the settings in the PowerMaster+ web UI.
- Service `run_command_test` (admin only): runs the command file set in the options once. The file can shut the host down. The button **Run command file test** does the same. Every user who may control the entities can press that button, so only grant control of the PowerMaster+ entities to users you trust with a host shutdown.
- Diagnostics (same as the PowerMaster+ Diagnostics page): buttons **Start battery test**, **Start alarm test**, **Start runtime estimation** and **Stop runtime estimation** (diagnostic category). Matching admin services: `start_battery_test`, `start_alarm_test`, `start_runtime_estimation`, `stop_runtime_estimation`. Runtime estimation discharges the battery under load until you stop it or the UPS finishes the test.
- **Connected Equipment** (UPS SETTING): sensors for how many loads are registered and how many are shutdown-protected (PowerMaster+ Remote). Empty outlet slots are ignored. Add/edit equipment in the PowerMaster+ UI; the outlet assignment must match the physical plug so Remotes on NCL outlets shut down before those outlets go dark.
- **Scheduled Shutdown** (UPS SETTING): sensors for schedule counts and the next shutdown/restore time. Each schedule gets a configuration switch **Scheduled shutdown active (…)**. An active schedule shuts down Local (and Remotes), then turns off the UPS output or an NCL bank; optional restore turns power back on.

## Options

Open the entry and choose **Configure** to change the defaults of the automatic shutdown settings:

- **Safety margin (minutes)**: added to the assumed OS shutdown time. Default: 3 min. Maximum: 30 min.
- **Assumed OS shutdown time**: shutdown time of the operating system until a measured value exists. Default: 3 min. Choices: 1–30 min (same steps as on the PowerMaster+ page).
- **Switch off the UPS after the OS shutdown**: same setting as on the PowerMaster+ page. Default: on.
- **Command file**: the command file that the command file test service runs. Default: `default`.

The same options are entities in the configuration category: the number **Safety margin**, the select **Assumed OS shutdown time setting**, the switch **Switch off the UPS after the OS shutdown**, and the text entity **Command file**. A change reloads the integration and calculates the shutdown time again.

## Limitations

- Writes the two shutdown settings on the UPS: automatically, as described above, or when you call the service `apply_recommended_shutdown_settings`. It writes its own options when you change the entities or the options. The command file test runs the configured command file. The diagnostic buttons/services start or stop battery test, alarm test and runtime estimation. Each **Scheduled shutdown active** switch updates that schedule’s `active` flag in PowerMaster+. No other control commands (equipment add/edit stays in the PowerMaster+ UI).
- The login protocol is reverse-engineered from the PowerMaster+ web UI and may change with a PowerMaster+ update.

## Supported devices

- **Supported:** PowerWalker UPS managed by PowerMaster+ Local, reached through its web service (default port `3052`).
- **Tested:** PowerWalker 500R (hardware 1.0.2) with PowerMaster+ 1.2.3.
- **Not tested:** other PowerWalker models and other PowerMaster+ versions.
- **Not supported:** other UPS brands. For those, use the Home Assistant [NUT integration](https://www.home-assistant.io/integrations/nut/).

## Use cases

- Watch the mains input and the battery state of the UPS on a dashboard.
- Get a notification when the UPS switches to battery power or the battery charge runs low.
- Log energy use and CO2 emissions of the UPS.
- Keep an eye on the battery test period and the calibration result.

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

To report a problem, download the diagnostics of the entry (**Settings → Devices & services → PowerMaster+ → Download diagnostics**). Credentials and personal data are redacted.

## Removal

1. Open **Settings → Devices & services**, select **PowerMaster+**.
2. Open the three-dot menu of the entry and select **Delete**.

Home Assistant removes the device and its entities. The PowerMaster+ device itself is not changed.

## License

Apache License 2.0, see [LICENSE](LICENSE).
