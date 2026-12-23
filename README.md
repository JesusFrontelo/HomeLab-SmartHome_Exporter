# HomeLab SmartHome Exporter

Prometheus exporter that discovers devices registered in SmartThings and
publishes inventory, reported health, and selected Samsung cooktop metrics to
Prometheus.

## Current scope

- List all devices accessible to the SmartThings CLI account, including devices
  that are offline.
- Fetch the device inventory and each device's status on every Prometheus
  scrape of `/metrics`.
- Let Prometheus `scrape_interval` control how often the exporter queries
  SmartThings.
- Use the SmartThings CLI for authentication and API access; the exporter does
  not store a SmartThings token.
- Export selected cooktop, burner, and hood state and capability metadata.
- Keep the previous inventory visible if an API request fails, and expose API
  reachability and the last successful discovery time.
- Do not export alarm events, serial numbers, or raw device status.

## Requirements

- Python 3.10 or newer
- The official SmartThings CLI installed and authorized for the same Linux user
  that runs the exporter

## Install

### Install the SmartThings CLI

Download the Linux standalone archive for your Raspberry Pi's CPU architecture
from the [official SmartThings CLI releases](https://github.com/SmartThingsCommunity/smartthings-cli/releases).
Extract the `smartthings` executable and place it in a directory on your
`PATH`, such as `~/.local/bin` or `/usr/local/bin`, then make sure it is
executable. The standalone binary does not require Node.js or npm. See the
[official CLI installation instructions](https://github.com/SmartThingsCommunity/smartthings-cli#installation)
for other platforms and installation options.

Verify that the CLI is available:

```bash
smartthings --version
```

When installing it under a user's home directory, make sure the systemd unit
uses that user's CLI path in `SMARTTHINGS_CLI_PATH`.

### Install the exporter

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

Authorize the CLI once as the Linux user that will run the exporter (including
the systemd service):

```bash
smartthings devices --json
```

This starts the SmartThings login flow if the CLI has not already been
authorized. The exporter and its systemd service do not perform or prompt for
the initial authorization; complete it before starting the service. The CLI
maintains and normally refreshes its own credentials. If authorization is
revoked or can no longer be refreshed, log in as the service user and repeat
the command above.

On a headless Raspberry Pi, complete the initial login over SSH using a local
port forward for ports `61973`-`61975`, then open the login URL in a browser on
your computer.

Start the exporter:

```bash
smarthome-exporter
```

### Run with systemd

The `smarthome-exporter.service` file is a template for this SmartThings
exporter. It assumes the project is installed in
`$HOME/HomeLab-SmartHome_Exporter` with its virtual environment in `.venv`.
Before installing the unit, replace `YOUR_LINUX_USER` with the Linux account
that authorized the CLI, and replace `/absolute/path/to/smartthings` with the
output of `command -v smartthings` for that account. If the project or virtual
environment is in a different location, update `WorkingDirectory` and
`ExecStart` in the unit as well.

After editing the unit, install and enable it:

```bash
sudo install -m 0644 smarthome-exporter.service /etc/systemd/system/smarthome-exporter.service
sudo systemctl daemon-reload
sudo systemctl enable --now smarthome-exporter.service
sudo systemctl status smarthome-exporter.service
```

View service logs with `journalctl -u smarthome-exporter.service`. The unit
starts this exporter only; if it is later combined with the Home Connect
exporter, revisit the service entry point and configuration.

Configuration:

| Variable | Required | Default | Description |
|---|---:|---:|---|
| `SMARTTHINGS_CLI_PATH` | no | `smartthings` | SmartThings CLI executable or absolute path |
| `SMARTTHINGS_EXPORTER_PORT` | no | `9815` | Local HTTP port serving `/metrics` |

The inventory metric uses the SmartThings device ID to distinguish devices;
serial numbers, room IDs, and raw device status are not exported.
Prometheus supplies its usual `job` and `instance` labels when scraping.

## Metrics

| Metric | Type | Labels | Meaning |
|---|---|---|---|
| `smarthome_smartthings_api_up` | gauge | — | `1` when the latest inventory request succeeded |
| `smarthome_exporter_last_success_timestamp_seconds` | gauge | — | Unix timestamp of the last successful discovery (`0` before the first success) |
| `smarthome_smartthings_devices_discovered` | gauge | — | Number of devices in the latest inventory |
| `smarthome_smartthings_device_info` | gauge | `device_id`, `label`, `name`, `manufacturer`, `model`, `manufacturer_code`, `device_type_id`, `device_type_name`, `integration_type`, `network_type` | Device inventory; constant value `1` |
| `smarthome_smartthings_device_health` | gauge | `device_id`, `state` | One-hot health state (`ONLINE`, `OFFLINE`, or `UNKNOWN`) |
| `smarthome_smartthings_device_status_api_up` | gauge | `device_id` | `1` when the latest status request succeeded |
| `smarthome_smartthings_device_status_last_success_timestamp_seconds` | gauge | `device_id` | Unix timestamp of the last successful device status request |
| `smarthome_smartthings_cooktop_component_enabled` | gauge | `device_id`, `component` | Whether SmartThings lists a cooktop component as enabled |
| `smarthome_smartthings_cooktop_operating_state` | gauge | `device_id`, `state` | One-hot current cooktop state |
| `smarthome_smartthings_cooktop_operating_state_supported` | gauge | `device_id`, `state` | One-hot state supported by the cooktop |
| `smarthome_smartthings_component_switch_on` | gauge | `device_id`, `component` | Component switch state (`1` on, `0` off) |
| `smarthome_smartthings_burner_heating_level` | gauge | `device_id`, `component` | Current manual heating level, not watts |
| `smarthome_smartthings_burner_heating_level_limit` | gauge | `device_id`, `component`, `bound` | Minimum or maximum manual level |
| `smarthome_smartthings_burner_heating_mode` | gauge | `device_id`, `component`, `mode` | One-hot current burner heating mode |
| `smarthome_smartthings_burner_heating_mode_supported` | gauge | `device_id`, `component`, `mode` | One-hot supported burner heating mode |
| `smarthome_smartthings_burner_residual_heat_state` | gauge | `device_id`, `component`, `state` | One-hot residual heat state |
| `smarthome_smartthings_component_countdown_seconds` | gauge | `device_id`, `component`, `kind` | Current or starting timer value in seconds |
| `smarthome_smartthings_component_countdown_state` | gauge | `device_id`, `component`, `state` | One-hot timer status |
| `smarthome_smartthings_hood_connection_state` | gauge | `device_id`, `state` | One-hot hood connection state |
| `smarthome_smartthings_hood_fan_speed` | gauge | `device_id` | Current hood fan speed level |
| `smarthome_smartthings_hood_fan_speed_limit` | gauge | `device_id`, `bound` | Minimum or maximum settable hood fan speed |
| `smarthome_smartthings_hood_fan_speed_supported` | gauge | `device_id`, `speed` | One-hot supported hood fan speed |
| `smarthome_smartthings_hood_lamp_brightness_state` | gauge | `device_id`, `state` | One-hot current hood lamp brightness |
| `smarthome_smartthings_hood_lamp_brightness_supported` | gauge | `device_id`, `brightness` | One-hot supported hood lamp brightness |
| `smarthome_smartthings_cooktop_lock_state` | gauge | `device_id`, `state` | One-hot cooktop lock state |

Metadata not returned by SmartThings is represented as `unknown`. A removed
device disappears from the inventory after the next successful refresh. Status
attributes that are missing, null, or unsupported are omitted rather than
represented as zero. Metrics are generated for all six burner components when
SmartThings reports their values. Alarm events are intentionally not exported
yet.

Each Prometheus scrape invokes the CLI once for the device list and once per
discovered device for its status. This makes the scrape wait for those CLI/API
requests; set Prometheus `scrape_timeout` high enough for the full refresh.
Multiple concurrent scrapes are serialized. Status failures are reported per
device and do not invalidate the inventory or erase that device's last
successful status metrics. The exporter must run as the Linux user that
completed the CLI login; systemd services may need `SMARTTHINGS_CLI_PATH` set
to the absolute CLI path.

## Prometheus scrape configuration

```yaml
- job_name: smart-home
  scrape_interval: 30s
  static_configs:
    - targets: ['raspberrypi:9815']
```

## Security

- SmartThings CLI credentials grant access to the account. Review the
  permissions shown during authorization and protect the Linux user's home
  directory and CLI credential files.
- The device ID is included in inventory metrics for unique identification.
  Restrict access to `/metrics` to trusted systems.
- Never commit CLI credentials, raw SmartThings responses, serial numbers, or
  raw remote-management data.
- The exporter binds to all interfaces by default through the Prometheus
  client's HTTP server. Restrict access to port `9815` with the host firewall
  or a loopback-only deployment if remote scraping is not required.
