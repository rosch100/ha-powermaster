# PowerMaster+ for Home Assistant

Read-only sensors for PowerWalker UPS devices managed by **PowerMaster+ Local**.
The integration logs in to the local PowerMaster+ web service the same way the
web UI does and reads the UPS status every 60 seconds.

> German version: [README.de.md](README.de.md)

## Sensors

| Sensor | Unit |
|---|---|
| Input voltage / frequency / state | V / Hz / text |
| Output voltage / frequency / load / state | V / Hz / % / text |
| Battery capacity / voltage / runtime / state | % / V / s / text |
| UPS state (text) | |
| Battery replaced date, next battery replacement (text) | |
| Output voltage setpoint, utility voltage limits, frequency mode | V / text |
| Low battery threshold / battery test period | % / s |
| Energy used / CO2 emission | kWh / kg |
| Last event, warning count | text / count |
| Runtime estimate, calibration date and result | s / text |

Configuration, maintenance, energy and warning sensors are diagnostic entities.

The device page shows the static UPS data: model (`500R`), rated power, and hardware version.

Not included: changing UPS settings. The integration only reads them.

## Setup

1. Open **Settings → Devices & services → Add integration** and choose **PowerMaster+**.
2. Enter the host (for example `192.168.254.3`), the port (`3052`), and an administrator account of PowerMaster+.

If the login fails later (for example after a password change), Home Assistant asks for the new password.

An existing YAML configuration (`sensor: platform: powermaster`) is imported into the UI automatically. Remove the YAML block afterwards.

## Requirements

- Home Assistant 2026.1.0 or newer
- PowerMaster+ Local reachable from Home Assistant (default port `3052`)
- A PowerMaster+ user account (the `admin` account works; the web UI has no separate read-only user)

## Installation

1. Add this repository as a custom repository in HACS (category: Integration).
2. Install **PowerMaster+** and restart Home Assistant.
3. Add the platform to `configuration.yaml`, with credentials in `secrets.yaml`:

```yaml
sensor:
  - platform: powermaster
    host: !secret powermaster_host
    port: !secret powermaster_port
    username: !secret powermaster_username
    password: !secret powermaster_password
```

```yaml
# secrets.yaml
powermaster_host: 192.168.1.10
powermaster_port: 3052
powermaster_username: admin
powermaster_password: "change-me"
```

## Security notes

- The integration stores nothing outside `secrets.yaml`. Passwords are never logged.
- PowerMaster+ offers no read-only account. Use a strong password and do not reuse it.
- Communication is plain HTTP inside the local network, as provided by PowerMaster+.

## Limitations

- Sensors only; no control commands.
- The login protocol is reverse-engineered from the PowerMaster+ web UI and may change with a PowerMaster+ update.

## License

Apache License 2.0, see [LICENSE](LICENSE).
