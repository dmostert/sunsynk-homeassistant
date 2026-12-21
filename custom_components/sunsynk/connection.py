"""Shared Modbus connection pool for the Sunsynk integration."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from sunsynk.connection import ModbusConnection, open_connection

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class _PooledConnection:
    """A Modbus connection shared by one or more config entries."""

    connection: ModbusConnection
    references: int = 0


@dataclass(slots=True)
class ConnectionPool:
    """Share one Modbus connection per port across inverters."""

    _connections: dict[str, _PooledConnection] = field(default_factory=dict)

    def acquire(
        self,
        port: str,
        *,
        timeout: int,
        message_spacing: float,
        baudrate: int = 9600,
    ) -> ModbusConnection:
        """Return the shared connection for ``port``, opening it if needed."""
        pooled = self._connections.get(port)
        if pooled is None:
            connection = open_connection(
                port,
                baudrate=baudrate,
                timeout=timeout,
                message_spacing=message_spacing,
            )
            pooled = _PooledConnection(connection=connection)
            self._connections[port] = pooled
            _LOGGER.debug("Opened shared Modbus connection for %s", port)
        else:
            _LOGGER.debug("Reusing shared Modbus connection for %s", port)
        pooled.references += 1
        return pooled.connection

    async def release(self, port: str) -> None:
        """Release a reference, closing the connection when unused."""
        pooled = self._connections.get(port)
        if pooled is None:
            return
        pooled.references -= 1
        if pooled.references > 0:
            return
        del self._connections[port]
        try:
            await pooled.connection.close()
        except Exception as err:  # pragma: no cover - best effort cleanup
            _LOGGER.debug("Error closing Modbus connection for %s: %s", port, err)
