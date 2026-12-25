# Sunsynk for Home Assistant

A Home Assistant custom integration (HACS-compatible) for **Sunsynk / Deye hybrid
inverters**. It is a native conversion of the
[kellerza/sunsynk](https://github.com/kellerza/sunsynk) Python library and
Home Assistant OS add-on: instead of running the add-on and publishing sensors
over MQTT, Home Assistant connects to the inverter directly and creates native
entities.

> **Disclaimer:** Use at your own risk, especially when writing settings to the
> inverter. See the original project's warning.

## Features

- **Native config flow** — add inverters from *Settings → Devices & Services*
  without YAML or MQTT.
- **Three connection methods** — Modbus TCP (including an mbusd/serial gateway),
  direct serial RS485, and a Solarman Wi-Fi dongle.
- **Automatic inverter detection** — reads the inverter identity (device type,
  protocol, serial number) and automatically selects the matching sensor
  profile (single-phase, three-phase, HV, micro-hybrid, etc.).
- **Native entities**:
  - read-only `sensor` and `binary_sensor` entities (power, battery, grid, PV,
    energy counters, temperatures, faults, state, …);
  - writable `number`, `switch`, `select` and `text` entities for inverter
    settings, program times and date/time.
- **Sensor groups and customisation** — choose preset groups, add individual
  sensors, override definition attributes, and tune Modbus polling parameters.
- **Shared Modbus connections** — multiple inverters on the same TCP gateway or
  serial bus share one connection.
- **Automatic connection recovery** — failed reads reset the Modbus/Solarman
  link and retry within the same poll; partial register-group failures keep
  available sensors online, and entities recover automatically on the next
  successful poll.
- **Local polling** — no cloud, no MQTT broker, and no add-on required.

## Installation

### HACS (custom repository)

1. Open HACS → **Integrations** → the three-dot menu → **Custom repositories**.
2. Add `https://github.com/dmostert/sunsynk-homeassistant` with category
   **Integration**.
3. Install **Sunsynk** and restart Home Assistant.

### Manual

Copy `custom_components/sunsynk` into your Home Assistant `config` directory and
restart Home Assistant:

```
config/
└── custom_components/
    └── sunsynk/
```

The integration depends on the `sunsynk` and `pysolarmanv5` PyPI packages.
Home Assistant installs pinned requirements from `manifest.json` automatically.

## Configuration

Add the integration from **Settings → Devices & Services → Add Integration →
Sunsynk** and choose a connection method.

### Modbus TCP

Use this for a Modbus TCP gateway, an mbusd TCP-to-RTU bridge, or an inverter
with a built-in/attached TCP Modbus interface.

| Field | Default | Description |
| --- | --- | --- |
| Name (optional) | — | Friendly name for the device. Defaults to `Sunsynk <serial>`. |
| Host | — | IP address or hostname of the gateway/inverter. |
| Port | `502` | Modbus TCP port. |
| Modbus device ID | `1` | Server/unit ID of the inverter. |

### Serial RS485

Use this when Home Assistant can access the serial device directly (for example
`/dev/ttyUSB0`).

| Field | Default | Description |
| --- | --- | --- |
| Name (optional) | — | Friendly name for the device. |
| Serial device | `/dev/ttyUSB0` | Path to the USB RS485 adapter or serial device. |
| Baud rate | `9600` | Serial baud rate (Deye/Sunsynk inverters usually use 9600). |
| Modbus device ID | `1` | Server/unit ID of the inverter. |

On Home Assistant OS the Core container may not have access to a USB serial
adapter. In that case run the original `mbusd` add-on (or another Modbus
TCP-to-RTU gateway) and connect this integration over **Modbus TCP**.

### Solarman Wi-Fi dongle

| Field | Default | Description |
| --- | --- | --- |
| Name (optional) | — | Friendly name for the device. |
| Host | — | IP address or hostname of the dongle. |
| Port | `8899` | Solarman dongle TCP port. |
| Dongle serial number | — | Serial number printed on the Solarman logger/dongle. |
| Modbus device ID | `1` | Server/unit ID of the inverter. |

The config flow connects to the inverter and reads its identity before saving,
so an unreachable inverter or wrong connection settings are reported in the UI.

## Options

Open the integration's **Configure** dialog to change:

- **Update interval** — polling interval in seconds (default `30`).
- **Sensor groups** — preset groups of entities to create. By default the
  integration enables *Energy management*, *Power flow card*, *Diagnostics*,
  *PV1*, *PV2*, and *Settings*:
  - *Energy management* — total battery charge/discharge, grid import/export
    and PV energy.
  - *Power flow card* — power, voltage, current, frequency, battery, grid,
    load, PV total and status sensors used by common power-flow dashboards.
  - *Diagnostics* — temperatures, warnings, faults, relay/BMS diagnostics.
  - *Settings* — export/grid-charge controls plus all *Prog 1–6* settings:
    time, power, capacity, charge, mode, sell and voltage.
  - *PV1* / *PV2* — per-MPPT PV power, voltage and current sensors.
  - *Advanced settings*, *Generator*, *Battery settings*, *Parallel*, *UPS*,
    and individual *PV3–PV8* MPPT groups.
  - *All sensors* — every non-constant sensor in the selected profile.
- **Extra sensors** — comma- or newline-separated individual sensor IDs or group
  names added on top of the selected groups.
- **Sensor definitions profile** — `auto` (default, detected from the inverter
  identity) or force `single-phase`, `single-phase-16kw`, `three-phase`,
  `three-phase-hv`, or `micro-hybrid-ess`.
- **Sensor overrides** — one `sensor.attribute=value` per line, for example:

  ```text
  battery_soc.factor=1
  grid_trickle_feed_power.max=1000
  ```

- **Modbus tuning** — timeout, read attempts, maximum register gap, read batch
  size, and message spacing. Increase message spacing/timeout on flaky RS485
  links.
- **Program time step** — minute interval for program-time select entities.
- **Number entity mode** — `auto`, `box`, or `slider`.
- **Manufacturer** — manufacturer name shown on the Home Assistant device
  (default `Sunsynk`).

Changing options reloads the integration. Sensor selection changes create or
remove entities on the next reload.

## Entities and platforms

| Platform | Purpose |
| --- | --- |
| `sensor` | Read-only numeric and text sensors (power, energy, temperature, status, fault, …), plus an RS485 timeout diagnostic counter. |
| `binary_sensor` | Read-only binary flags such as grid connected / inverter enabled. |
| `number` | Writable numeric settings, with dynamic limits where the library derives min/max from other sensors. |
| `switch` | Writable on/off settings (including bitmask-backed settings). |
| `select` | Writable enumerated settings and program times. |
| `text` | Writable text/date-time settings such as the inverter date and time. |

The selected sensor groups are only a starting point: enable more groups or add
individual sensor IDs in the options to expose additional settings or
diagnostics.

## Differences from the add-on

- No MQTT broker or separate add-on process is required.
- Sensors are native Home Assistant entities on one device per inverter.
- The add-on's advanced MQTT reporting schemes (near-realtime mode, significant
  change averaging, per-sensor schedules) are replaced by a single configurable
  polling interval and Home Assistant's own recorder/statistics.
- Do **not** run the add-on and this integration against the same inverter/serial
  port at the same time; stop the add-on first.
- The add-on's `sensors_first_inverter` concept is not needed because each
  inverter is its own config entry with its own sensor selection.

## Troubleshooting

- **Cannot connect** — check the host/port, Modbus device ID, dongle serial
  number or serial path/baud rate. Make sure no other process (such as the
  add-on or another Modbus client) is using the same serial port.
- **Some entities are `unknown`** — the selected profile may include registers
  not present on that firmware. Try a different profile or select only the
  groups/sensors your inverter supports. Check the integration logs for Modbus
  read errors; the fault details are also in `HOME_ASSISTANT` logs under
  `custom_components.sunsynk` and `sunsynk`.
- **Connection drops / entities became unavailable** — the integration resets
  the connection after any read failure and retries automatically, both within
  the same poll and on subsequent polls. If sensors only partially update, the
  successful groups are kept. Check the logs for `Read attempt ... resetting the
  connection` messages; the **RS485 timeouts** diagnostic sensor also reports a
  `connection_resets` attribute.
- **Slow or flaky reads** — raise *Message spacing* and *Timeout*, or use an
  mbusd gateway instead of direct serial.
- **Entity IDs changed** — unique IDs are based on the inverter serial number
  and sensor ID; entity IDs are derived from the device and sensor names. Use
  the entity registry to rename them if needed.

## Development and tests

```bash
python -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/pytest -q
.venv/bin/ruff check custom_components tests
```

## Credits

This integration builds directly on the
[kellerza/sunsynk](https://github.com/kellerza/sunsynk) project by Johann
Kellerman and contributors, including its sensor definitions, identity handling
and Modbus/Solarman connection library. The original project is licensed under
the Apache License 2.0; see `LICENSE` and `NOTICE`.
