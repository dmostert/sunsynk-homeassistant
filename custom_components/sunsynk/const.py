"""Constants for the Sunsynk integration."""

from __future__ import annotations

from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "sunsynk"
NAME: Final = "Sunsynk"
MANUFACTURER: Final = "Sunsynk"

PLATFORMS: Final = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TEXT,
]

# ---------------------------------------------------------------------------
# Config entry data
# ---------------------------------------------------------------------------
CONF_CONNECTION_TYPE: Final = "connection_type"
CONF_HOST: Final = "host"
CONF_PORT: Final = "port"
CONF_DEVICE: Final = "device"
CONF_BAUDRATE: Final = "baudrate"
CONF_MODBUS_ID: Final = "modbus_id"
CONF_DONGLE_SERIAL_NUMBER: Final = "dongle_serial_number"
CONF_NAME: Final = "name"
CONF_SERIAL: Final = "serial"
CONF_DEVICE_TYPE: Final = "device_type"
CONF_DEVICE_TYPE_CODE: Final = "device_type_code"
CONF_PROTOCOL: Final = "protocol"

CONNECTION_TCP: Final = "tcp"
CONNECTION_SERIAL: Final = "serial"
CONNECTION_SOLARMAN: Final = "solarman"

CONNECTION_TYPES: Final = [
    CONNECTION_TCP,
    CONNECTION_SERIAL,
    CONNECTION_SOLARMAN,
]

DEFAULT_TCP_PORT: Final = 502
DEFAULT_SOLARMAN_PORT: Final = 8899
DEFAULT_BAUDRATE: Final = 9600
DEFAULT_MODBUS_ID: Final = 1
DEFAULT_SERIAL_DEVICE: Final = "/dev/ttyUSB0"

BAUDRATES: Final = [9600, 19200, 38400, 57600, 115200]

# ---------------------------------------------------------------------------
# Options
# ---------------------------------------------------------------------------
CONF_UPDATE_INTERVAL: Final = "update_interval"
CONF_SENSOR_GROUPS: Final = "sensor_groups"
CONF_EXTRA_SENSORS: Final = "extra_sensors"
CONF_SENSOR_DEFINITIONS: Final = "sensor_definitions"
CONF_SENSOR_OVERRIDES: Final = "sensor_overrides"
CONF_TIMEOUT: Final = "timeout"
CONF_READ_ATTEMPTS: Final = "read_attempts"
CONF_ALLOW_GAP: Final = "allow_gap"
CONF_BATCH_SIZE: Final = "batch_size"
CONF_MESSAGE_SPACING: Final = "message_spacing"
CONF_PROG_TIME_INTERVAL: Final = "prog_time_interval"
CONF_NUMBER_MODE: Final = "number_mode"
CONF_MANUFACTURER: Final = "manufacturer"

SENSOR_DEFINITIONS_AUTO: Final = "auto"

DEFAULT_UPDATE_INTERVAL: Final = 30
MIN_UPDATE_INTERVAL: Final = 5
MAX_UPDATE_INTERVAL: Final = 3600

DEFAULT_SENSOR_GROUPS: Final = [
    "energy_management",
    "power_flow_card",
    "diagnostics",
    "pv1",
    "pv2",
    "settings",
]

# Default groups used by older config entries (kept for entry migration).
LEGACY_DEFAULT_SENSOR_GROUPS: Final = [
    "energy_management",
    "power_flow_card",
    "diagnostics",
]

DEFAULT_TIMEOUT: Final = 3
MIN_TIMEOUT: Final = 1
MAX_TIMEOUT: Final = 15

DEFAULT_READ_ATTEMPTS: Final = 3
MIN_READ_ATTEMPTS: Final = 1
MAX_READ_ATTEMPTS: Final = 5

DEFAULT_ALLOW_GAP: Final = 2
MIN_ALLOW_GAP: Final = 1
MAX_ALLOW_GAP: Final = 50

DEFAULT_BATCH_SIZE: Final = 20
MIN_BATCH_SIZE: Final = 1
MAX_BATCH_SIZE: Final = 100

DEFAULT_MESSAGE_SPACING: Final = 0.05
MIN_MESSAGE_SPACING: Final = 0.0
MAX_MESSAGE_SPACING: Final = 2.0

DEFAULT_PROG_TIME_INTERVAL: Final = 15
PROG_TIME_INTERVALS: Final = [5, 10, 15, 30, 45, 60]

DEFAULT_NUMBER_MODE: Final = "auto"
NUMBER_MODES: Final = ["auto", "box", "slider"]

DEFAULT_MANUFACTURER: Final = "Sunsynk"
