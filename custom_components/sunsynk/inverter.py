"""Inverter connection helpers for the Sunsynk integration."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, cast
from urllib.parse import urlparse

from sunsynk import Sunsynk
from sunsynk.connection import ModbusConnection, open_connection
from sunsynk.identity import Identity, suggested_sensor_definitions
from sunsynk.solarman import SolarmanUnit
from sunsynk.sunsynk import HoldingUnit

from .const import (
    CONF_ALLOW_GAP,
    CONF_BATCH_SIZE,
    CONF_BAUDRATE,
    CONF_CONNECTION_TYPE,
    CONF_DEVICE,
    CONF_DONGLE_SERIAL_NUMBER,
    CONF_HOST,
    CONF_MESSAGE_SPACING,
    CONF_MODBUS_ID,
    CONF_PORT,
    CONF_READ_ATTEMPTS,
    CONF_TIMEOUT,
    CONNECTION_SERIAL,
    CONNECTION_SOLARMAN,
    CONNECTION_TCP,
    DEFAULT_ALLOW_GAP,
    DEFAULT_BATCH_SIZE,
    DEFAULT_BAUDRATE,
    DEFAULT_MESSAGE_SPACING,
    DEFAULT_MODBUS_ID,
    DEFAULT_READ_ATTEMPTS,
    DEFAULT_SOLARMAN_PORT,
    DEFAULT_TCP_PORT,
    DEFAULT_TIMEOUT,
)

_LOGGER = logging.getLogger(__name__)


class InverterError(Exception):
    """Raised when an inverter cannot be reached or identified."""


@dataclass(frozen=True, slots=True)
class InverterIdentity:
    """Identity information read from holding registers 0-7."""

    device_type_code: int
    device_type: str
    protocol: str
    serial: str

    @property
    def suggested_profile(self) -> str:
        """Return the suggested sensor definitions profile."""
        return suggested_sensor_definitions(self.device_type_code)


def _format_host(host: str) -> str:
    """Format an IPv6 host for use in a URL."""
    host = host.strip()
    if ":" in host and not host.startswith("["):
        return f"[{host}]"
    return host


def is_solarman_port(port: str) -> bool:
    """Return True when the port selects the Solarman dongle transport."""
    return urlparse(port).scheme in {"solarman", "solarman-tcp"}


def is_solarman_data(data: dict[str, Any]) -> bool:
    """Return True when config entry data describes a Solarman connection."""
    if data.get(CONF_CONNECTION_TYPE) == CONNECTION_SOLARMAN:
        return True
    port = build_port_url(data)
    return is_solarman_port(port)


def build_port_url(data: dict[str, Any]) -> str:
    """Build the library port URL from config entry data."""
    connection_type = data.get(CONF_CONNECTION_TYPE, CONNECTION_TCP)

    if connection_type == CONNECTION_SERIAL:
        return str(data.get(CONF_DEVICE, "")).strip()

    host = _format_host(str(data.get(CONF_HOST, "")))
    if connection_type == CONNECTION_SOLARMAN:
        port = int(data.get(CONF_PORT, DEFAULT_SOLARMAN_PORT) or DEFAULT_SOLARMAN_PORT)
        return f"solarman-tcp://{host}:{port}"

    port = int(data.get(CONF_PORT, DEFAULT_TCP_PORT) or DEFAULT_TCP_PORT)
    return f"tcp://{host}:{port}"


def build_sunsynk(
    data: dict[str, Any],
    options: dict[str, Any] | None = None,
    *,
    connection: ModbusConnection | None = None,
) -> Sunsynk:
    """Create a Sunsynk device from config entry data and options.

    When ``connection`` is provided, the resulting Sunsynk instance shares that
    Modbus connection and uses ``data[CONF_MODBUS_ID]`` as the unit id.
    """
    options = options or {}
    timeout = int(options.get(CONF_TIMEOUT, DEFAULT_TIMEOUT))
    read_attempts = int(options.get(CONF_READ_ATTEMPTS, DEFAULT_READ_ATTEMPTS))
    batch_size = int(options.get(CONF_BATCH_SIZE, DEFAULT_BATCH_SIZE))
    allow_gap = int(options.get(CONF_ALLOW_GAP, DEFAULT_ALLOW_GAP))
    modbus_id = int(data.get(CONF_MODBUS_ID, DEFAULT_MODBUS_ID))
    port = build_port_url(data)

    if is_solarman_port(port):
        dongle_serial = int(data.get(CONF_DONGLE_SERIAL_NUMBER, 0))
        unit = SolarmanUnit(
            port=port,
            dongle_serial_number=dongle_serial,
            server_id=modbus_id,
            timeout=timeout,
        )
        return Sunsynk(
            unit=unit,
            port=port,
            timeout=timeout,
            read_attempts=read_attempts,
            read_sensors_batch_size=batch_size,
            allow_gap=allow_gap,
        )

    if connection is None:
        baudrate = int(data.get(CONF_BAUDRATE, DEFAULT_BAUDRATE))
        message_spacing = float(
            options.get(CONF_MESSAGE_SPACING, DEFAULT_MESSAGE_SPACING)
        )
        connection = open_connection(
            port,
            baudrate=baudrate,
            timeout=timeout,
            message_spacing=message_spacing,
        )

    return Sunsynk(
        # TmodbusUnit async methods type as Coroutine while HoldingUnit uses
        # CoroutineType; they are the same callable at runtime.
        unit=cast(HoldingUnit, connection.for_unit(modbus_id)),
        connection=connection,
        port=port,
        timeout=timeout,
        read_attempts=read_attempts,
        read_sensors_batch_size=batch_size,
        allow_gap=allow_gap,
    )


async def async_identify(sunsynk: Sunsynk) -> InverterIdentity:
    """Read the inverter identity from registers 0-7."""
    component = Identity(sunsynk.retrying_unit)  # type: ignore[arg-type]
    await component.async_update()
    serial = str(component.serial).replace("\x00", "").strip()
    return InverterIdentity(
        device_type_code=int(component.device_type_code),
        device_type=str(component.device_type),
        protocol=str(component.protocol),
        serial=serial,
    )


async def async_reset_sunsynk_connection(sunsynk: Sunsynk) -> None:
    """Drop the current link so the next request opens a fresh connection.

    Unlike ``async_close_sunsynk`` this keeps a pooled Modbus connection
    reusable: disconnect drops the socket/serial handle, and the next connect
    or request transparently reconnects.
    """
    try:
        if sunsynk.connection is not None:
            await sunsynk.connection.disconnect()
            return
        disconnect = getattr(sunsynk.unit, "disconnect", None)
        if disconnect is not None:
            await disconnect()
    except Exception as err:  # pragma: no cover - best effort cleanup
        _LOGGER.debug("Error resetting inverter connection: %s", err)


async def async_close_sunsynk(sunsynk: Sunsynk) -> None:
    """Close a Sunsynk instance that owns its connection."""
    try:
        if sunsynk.connection is not None:
            await sunsynk.connection.close()
            return
        disconnect = getattr(sunsynk.unit, "disconnect", None)
        if disconnect is not None:
            await disconnect()
    except Exception as err:  # pragma: no cover - best effort cleanup
        _LOGGER.debug("Error closing inverter connection: %s", err)


async def async_probe(
    data: dict[str, Any], options: dict[str, Any] | None = None
) -> InverterIdentity:
    """Connect to an inverter, read its identity and close the connection."""
    sunsynk: Sunsynk | None = None
    try:
        sunsynk = build_sunsynk(data, options)
        await sunsynk.connect()
        return await async_identify(sunsynk)
    except Exception as err:
        detail = str(err).strip() or type(err).__name__
        raise InverterError(f"Unable to connect to inverter: {detail}") from err
    finally:
        if sunsynk is not None:
            await async_close_sunsynk(sunsynk)
