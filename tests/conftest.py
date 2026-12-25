"""Shared fixtures for the Sunsynk integration tests."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from sunsynk import Sunsynk

from custom_components.sunsynk.const import (
    CONF_ALLOW_GAP,
    CONF_BATCH_SIZE,
    CONF_CONNECTION_TYPE,
    CONF_DEVICE_TYPE,
    CONF_DEVICE_TYPE_CODE,
    CONF_EXTRA_SENSORS,
    CONF_HOST,
    CONF_MODBUS_ID,
    CONF_NAME,
    CONF_PORT,
    CONF_PROTOCOL,
    CONF_READ_ATTEMPTS,
    CONF_SENSOR_GROUPS,
    CONF_SERIAL,
    CONF_TIMEOUT,
    CONNECTION_TCP,
    DOMAIN,
)
from custom_components.sunsynk.inverter import InverterIdentity

TEST_SERIAL = "1234567890"
TEST_IDENTITY = InverterIdentity(
    device_type_code=0x103,
    device_type="Single-phase hybrid",
    protocol="1.2",
    serial=TEST_SERIAL,
)

TEST_EXTRA_SENSORS = ",".join(
    [
        "battery_soc",
        "battery_voltage",
        "grid_connected",
        "use_timer",
        "grid_trickle_feed_power",
        "load_limit",
        "date_time",
    ]
)

DEFAULT_REGISTERS: dict[int, int] = {
    16: 50000,  # Rated power 5000.0 W (low word)
    17: 0,  # Rated power high word
    22: (26 << 8) + 12,  # Date time: 2026-12-20 22:35:00
    23: (20 << 8) + 22,
    24: (35 << 8) + 0,
    183: 5200,  # Battery voltage 52.00 V
    184: 55,  # Battery SOC 55 %
    194: 1,  # Grid connected
    206: 10,  # Grid trickle feed power
    244: 0,  # Load limit: Allow Export
    248: 1,  # Use timer
}


class FakeHoldingUnit:
    """In-memory holding register unit compatible with Sunsynk."""

    def __init__(self, registers: dict[int, int] | None = None) -> None:
        """Initialise the register map."""
        self.registers: dict[int, int] = dict(
            DEFAULT_REGISTERS if registers is None else registers
        )
        self.connected = True
        self.writes: list[tuple[int, list[int]]] = []
        self.read_calls = 0
        self.disconnect_calls = 0
        self.read_error: Exception | None = None
        self.write_error: Exception | None = None

    async def read_holding_registers(self, address: int, count: int) -> list[int]:
        """Read holding registers."""
        self.read_calls += 1
        if self.read_error is not None:
            raise self.read_error
        return [self.registers.get(addr, 0) for addr in range(address, address + count)]

    async def write_registers(self, address: int, values: list[int]) -> None:
        """Write holding registers."""
        if self.write_error is not None:
            raise self.write_error
        self.writes.append((address, list(values)))
        for offset, value in enumerate(values):
            self.registers[address + offset] = value & 0xFFFF

    async def disconnect(self) -> None:
        """Simulate dropping the inverter link."""
        self.disconnect_calls += 1


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Make the custom integration loadable in every test."""
    yield


@pytest.fixture
def fake_unit() -> FakeHoldingUnit:
    """Return a fake holding unit with sample inverter registers."""
    return FakeHoldingUnit()


@pytest.fixture
def fake_inverter(
    monkeypatch: pytest.MonkeyPatch, fake_unit: FakeHoldingUnit
) -> FakeHoldingUnit:
    """Patch the integration so setup uses the fake inverter."""

    def _fake_build_sunsynk(
        data: dict[str, Any],
        options: dict[str, Any] | None = None,
        *,
        connection: Any = None,
    ) -> Sunsynk:
        return Sunsynk(
            unit=fake_unit,
            port="fake://inverter",
            timeout=1,
            read_attempts=1,
            read_sensors_batch_size=20,
            allow_gap=2,
        )

    async def _fake_identify(sunsynk: Sunsynk) -> InverterIdentity:
        return TEST_IDENTITY

    monkeypatch.setattr("custom_components.sunsynk.build_sunsynk", _fake_build_sunsynk)
    monkeypatch.setattr("custom_components.sunsynk.async_identify", _fake_identify)
    return fake_unit


@pytest.fixture
def make_entry() -> Callable[..., MockConfigEntry]:
    """Return a factory for Sunsynk config entries."""

    def _make(**kwargs: Any) -> MockConfigEntry:
        options: dict[str, Any] = {
            CONF_SENSOR_GROUPS: [],
            CONF_EXTRA_SENSORS: TEST_EXTRA_SENSORS,
            CONF_TIMEOUT: 1,
            CONF_READ_ATTEMPTS: 1,
            CONF_ALLOW_GAP: 2,
            CONF_BATCH_SIZE: 20,
        }
        options.update(kwargs.pop("options", {}))
        data: dict[str, Any] = {
            CONF_CONNECTION_TYPE: CONNECTION_TCP,
            CONF_HOST: "inverter.local",
            CONF_PORT: 502,
            CONF_MODBUS_ID: 1,
            CONF_NAME: "Sunsynk Test",
            CONF_SERIAL: TEST_SERIAL,
            CONF_DEVICE_TYPE: TEST_IDENTITY.device_type,
            CONF_DEVICE_TYPE_CODE: TEST_IDENTITY.device_type_code,
            CONF_PROTOCOL: TEST_IDENTITY.protocol,
        }
        data.update(kwargs.pop("data", {}))
        return MockConfigEntry(
            domain=DOMAIN,
            title="Sunsynk Test",
            unique_id=kwargs.pop("unique_id", TEST_SERIAL),
            data=data,
            options=options,
            **kwargs,
        )

    return _make


@pytest.fixture
def config_entry(make_entry: Callable[..., MockConfigEntry]) -> MockConfigEntry:
    """Return a default Sunsynk config entry."""
    return make_entry()


@pytest.fixture
async def setup_entry(
    hass: HomeAssistant,
    fake_inverter: FakeHoldingUnit,
    config_entry: MockConfigEntry,
) -> MockConfigEntry:
    """Add the config entry and set it up."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry
