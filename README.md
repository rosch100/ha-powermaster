# PowerMaster+ for Home Assistant

Read-only sensors for PowerWalker UPS devices managed by **PowerMaster+ Local**.
The integration logs in to the local PowerMaster+ web service the same way the
web UI does and reads the UPS status every 60 seconds.

> German version: [README.de.md](README.de.md)

## Sensors

Names follow the Home Assistant NUT integration where a value has an equivalent there.

| Sensor | Unit |
|---|---|
| Status | text |
| Input voltage / Input frequency / Input state | V / Hz / text |
| Output voltage / Output frequency / Output state / Load | V / Hz / text / % |
| Battery charge / Battery voltage / Battery runtime / Battery state | % / V / s / text |
| Nominal output voltage, High / Low voltage transfer, Frequency mode | V / V / text |
| Low battery setpoint / Battery test period | % / s |
| Battery date / Next battery replacement | text |
| Energy used / CO2 emission | kWh / kg |
| Last event / Warning count | text / count |
| Runtime estimate / Runtime calibration date / Runtime calibration result | s / text |

Diagnostic sensors (configuration, battery dates, calibration, CO2, last event and warnings) are disabled by default. Enable them under the entity settings if needed.

The device page shows the static UPS data: model (`500R`), rated power, and hardware version.

Not included: changing UPS settings. The integration only reads them.

## Setup

1. Open **Settings → Devices & services → Add integration** and choose **PowerMaster+**.
2. Enter the host (for example `192.168.254.3`), the port (`3052`), and an administrator account of PowerMaster+.

If the login fails later (for example after a password change), Home Assistant asks for the new password. Port, username and password can be changed later with **Reconfigure** on the entry.

An existing YAML configuration (`sensor: platform: powermaster`) is imported into the UI automatically. Remove the YAML block afterwards.

## Requirements

- Home Assistant 2026.1.0 or newer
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

## Limitations

- Sensors only; no control commands.
- The login protocol is reverse-engineered from the PowerMaster+ web UI and may change with a PowerMaster+ update.

## Supported devices

- **Supported:** PowerWalker UPS managed by PowerMaster+ Local, reached through its web service (default port `3052`).
- **Tested:** PowerWalker 500R (hardware 1.0.2) with PowerMaster+ 1.2.3.
- **Not tested:** other PowerWalker models and other PowerMaster+ versions.
- **Not supported:** other UPS brands. For those, use the Home Assistant [NUT integration](https://www.home-assistant.io/integrations/nut/).

## Use cases

- Watch the mains input and the battery state of the UPS on a dashboard.
- Get a notification when the UPS switches to battery power or the battery charge runs low.
- Log energy use and CO2 emission of the UPS.
- Keep an eye on the battery test period and the calibration result.

## Automation examples

Notify on a mains failure (the input state is not `Normal`):

```yaml
alias: "PowerMaster: mains failure"
triggers:
  - trigger: template
    value_template: >-
      {{ states('sensor.powermaster_500r_input_state')
         not in ['Normal', 'unavailable', 'unknown'] }}
actions:
  - action: notify.send_message
    target:
      entity_id: notify.my_device
    data:
      message: "UPS input state: {{ states('sensor.powermaster_500r_input_state') }}"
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

Replace `notify.my_device` with your own notification target. The entity IDs use the device name `PowerMaster 500R`.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| The entry shows *Login failed* or asks for re-authentication | The password was changed on the UPS. Enter the current password in the re-authentication dialog, or use **Reconfigure** on the entry. |
| *Cannot connect* | Check the host and port (`3052`). Open `http://<host>:3052/local/` in a browser from the Home Assistant host. |
| Battery entities are *unavailable* | The UPS reports *Not Present*: no battery is detected. Battery values are unavailable until a battery is detected. |
| Diagnostic sensors are missing | Diagnostic sensors are disabled by default. Enable them under the entity settings. |
| A YAML repair issue is shown | Remove the `platform: powermaster` block from `configuration.yaml`. |

To report a problem, download the diagnostics of the entry (**Settings → Devices & services → PowerMaster+ → Download diagnostics**). Credentials and personal data are redacted.

## Removal

1. Open **Settings → Devices & services**, select **PowerMaster+**.
2. Open the three-dot menu of the entry and select **Delete**.

Home Assistant removes the device and its entities. The PowerMaster+ device itself is not changed.

## License

Apache License 2.0, see [LICENSE](LICENSE).
