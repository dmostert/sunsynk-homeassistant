"""Tests for inverter entities, polling and writes."""

from __future__ import annotations

import asyncio

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from sunsynk.rwsensors import NumberRWSensor

from custom_components.sunsynk.const import CONF_SENSOR_GROUPS, DOMAIN

from .conftest import TEST_IDENTITY, FakeHoldingUnit


async def test_setup_creates_expected_entities(
    hass: HomeAssistant, setup_entry
) -> None:
    """Setup decodes initial register values into entities."""
    entries = hass.config_entries.async_entries(DOMAIN)
    assert len(entries) == 1
    assert setup_entry.state is ConfigEntryState.LOADED

    soc = hass.states.get("sensor.sunsynk_test_battery_soc")
    assert soc is not None
    assert soc.state == "55"
    assert soc.attributes["unit_of_measurement"] == "%"
    assert soc.attributes["device_class"] == "battery"
    assert soc.attributes["state_class"] == "measurement"

    voltage = hass.states.get("sensor.sunsynk_test_battery_voltage")
    assert voltage is not None
    assert voltage.state == "52"
    assert voltage.attributes["unit_of_measurement"] == "V"
    assert voltage.attributes["device_class"] == "voltage"

    connected = hass.states.get("binary_sensor.sunsynk_test_grid_connected")
    assert connected is not None
    assert connected.state == "on"

    timeout = hass.states.get("sensor.sunsynk_test_rs485_timeouts")
    assert timeout is not None
    assert timeout.state == "0"
    assert timeout.attributes["connection_resets"] == 0
    registry_entry = er.async_get(hass).async_get("sensor.sunsynk_test_rs485_timeouts")
    assert registry_entry is not None
    assert registry_entry.entity_category is EntityCategory.DIAGNOSTIC


async def test_number_write_and_readback(
    hass: HomeAssistant,
    setup_entry,
    fake_inverter: FakeHoldingUnit,
) -> None:
    """Number entities write a register and refresh their state."""
    entity_id = "number.sunsynk_test_grid_trickle_feed_power"
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == "10"
    assert state.attributes["min"] == -500
    assert state.attributes["max"] == 500
    assert state.attributes["mode"] == "auto"

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": entity_id, "value": 123},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert fake_inverter.registers[206] == 123
    assert fake_inverter.writes[-1] == (206, [123])
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == "123"


async def test_switch_turn_off_and_on(
    hass: HomeAssistant,
    setup_entry,
    fake_inverter: FakeHoldingUnit,
) -> None:
    """Switch entities clear and set their bitmask register."""
    entity_id = "switch.sunsynk_test_use_timer"
    assert hass.states.get(entity_id).state == "on"

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": entity_id}, blocking=True
    )
    await hass.async_block_till_done()
    assert fake_inverter.registers[248] == 0
    assert hass.states.get(entity_id).state == "off"

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": entity_id}, blocking=True
    )
    await hass.async_block_till_done()
    assert fake_inverter.registers[248] == 1
    assert hass.states.get(entity_id).state == "on"


async def test_select_write(
    hass: HomeAssistant,
    setup_entry,
    fake_inverter: FakeHoldingUnit,
) -> None:
    """Select entities write the option's register value."""
    entity_id = "select.sunsynk_test_load_limit"
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == "Allow Export"
    assert state.attributes["options"] == [
        "Allow Export",
        "Essentials",
        "Zero Export",
    ]

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": entity_id, "option": "Essentials"},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert fake_inverter.registers[244] == 1
    assert hass.states.get(entity_id).state == "Essentials"


async def test_text_write_system_time(
    hass: HomeAssistant,
    setup_entry,
    fake_inverter: FakeHoldingUnit,
) -> None:
    """Text entities write multi-register values such as date/time."""
    entity_id = "text.sunsynk_test_date_time"
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == "2026-12-20 22:35:00"

    await hass.services.async_call(
        "text",
        "set_value",
        {"entity_id": entity_id, "value": "2027-01-02 03:04:05"},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert fake_inverter.registers[22] == (27 << 8) + 1
    assert fake_inverter.registers[23] == (2 << 8) + 3
    assert fake_inverter.registers[24] == (4 << 8) + 5
    assert hass.states.get(entity_id).state == "2027-01-02 3:04:05"


async def test_poll_updates_and_failure_marks_unavailable(
    hass: HomeAssistant,
    setup_entry,
    fake_inverter: FakeHoldingUnit,
) -> None:
    """Coordinator refreshes update values and report failures."""
    coordinator = setup_entry.runtime_data.coordinator
    soc_entity_id = "sensor.sunsynk_test_battery_soc"
    connected_entity_id = "binary_sensor.sunsynk_test_grid_connected"

    fake_inverter.registers[184] = 77
    fake_inverter.registers[194] = 0
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert coordinator.last_update_success
    assert hass.states.get(soc_entity_id).state == "77"
    assert hass.states.get(connected_entity_id).state == "off"

    fake_inverter.read_error = TimeoutError("no reply")
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert not coordinator.last_update_success
    assert hass.states.get(soc_entity_id).state == "unavailable"

    fake_inverter.read_error = None
    fake_inverter.registers[184] = 88
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.last_update_success
    assert hass.states.get(soc_entity_id).state == "88"


async def test_write_failure_raises_home_assistant_error(
    hass: HomeAssistant,
    setup_entry,
    fake_inverter: FakeHoldingUnit,
) -> None:
    """A failed Modbus write is surfaced as a Home Assistant error."""
    coordinator = setup_entry.runtime_data.coordinator
    sensor = next(
        sensor
        for sensor in coordinator.visible_sensors
        if isinstance(sensor, NumberRWSensor) and sensor.id == "grid_trickle_feed_power"
    )
    fake_inverter.write_error = OSError("write failed")

    with pytest.raises(HomeAssistantError, match="Failed to set"):
        await coordinator.async_write_sensor(sensor, 42)
    assert coordinator.connection_resets == 1
    assert fake_inverter.disconnect_calls == 1


async def test_first_refresh_failure_retries_setup(
    hass: HomeAssistant,
    fake_inverter: FakeHoldingUnit,
    make_entry,
) -> None:
    """A failed first poll leaves the entry in setup retry state."""
    entry = make_entry()
    entry.add_to_hass(hass)
    fake_inverter.read_error = TimeoutError("offline")

    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_unload_entry(
    hass: HomeAssistant,
    setup_entry,
    fake_inverter: FakeHoldingUnit,
) -> None:
    """Unloading releases platforms and the shared connection."""
    assert await hass.config_entries.async_unload(setup_entry.entry_id)
    await hass.async_block_till_done()
    assert setup_entry.state is ConfigEntryState.NOT_LOADED
    assert getattr(setup_entry, "runtime_data", None) is None
    assert not hass.data[DOMAIN]._connections


async def test_sensor_override_changes_entity(
    hass: HomeAssistant,
    fake_inverter: FakeHoldingUnit,
    make_entry,
) -> None:
    """Sensor overrides from options affect decoded values."""
    entry = make_entry(
        options={
            CONF_SENSOR_GROUPS: [],
            "extra_sensors": "battery_voltage",
            "sensor_overrides": "battery_voltage.factor=0.1",
        }
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # 5200 * 0.1 = 520.0 -> 520
    assert hass.states.get("sensor.sunsynk_test_battery_voltage").state == "520"


async def test_time_select_and_dynamic_number_limits(
    hass: HomeAssistant,
    fake_inverter: FakeHoldingUnit,
    make_entry,
) -> None:
    """Time selects use dynamic options and numbers resolve sensor bounds."""
    entry = make_entry(
        options={
            CONF_SENSOR_GROUPS: [],
            "extra_sensors": "prog1_time, prog1_power",
            "prog_time_interval": 15,
        }
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    number_id = "number.sunsynk_test_prog1_power"
    number = hass.states.get(number_id)
    assert number is not None
    assert number.attributes["max"] == 5000
    assert number.state == "0"

    select_id = "select.sunsynk_test_prog1_time"
    select = hass.states.get(select_id)
    assert select is not None
    assert "6:00" in select.attributes["options"]

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": select_id, "option": "6:00"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert fake_inverter.registers[250] == 600
    assert hass.states.get(select_id).state == "6:00"


async def test_shared_connection_between_entries(
    hass: HomeAssistant,
    fake_inverter: FakeHoldingUnit,
    make_entry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two entries on the same Modbus port share one connection."""
    from custom_components.sunsynk.inverter import InverterIdentity

    identities = iter(
        [
            TEST_IDENTITY,
            InverterIdentity(
                device_type_code=0x103,
                device_type="Single-phase hybrid",
                protocol="1.2",
                serial="2222222222",
            ),
        ]
    )

    async def _identify(_sunsynk) -> InverterIdentity:
        return next(identities)

    monkeypatch.setattr("custom_components.sunsynk.async_identify", _identify)

    first = make_entry(
        unique_id="serial-1", data={"serial": "serial-1", "modbus_id": 1}
    )
    second = make_entry(
        unique_id="serial-2", data={"serial": "serial-2", "modbus_id": 2}
    )
    first.add_to_hass(hass)
    second.add_to_hass(hass)

    assert await hass.config_entries.async_setup(first.entry_id)
    await hass.async_block_till_done()
    assert first.state is ConfigEntryState.LOADED
    assert second.state is ConfigEntryState.LOADED

    pool = hass.data[DOMAIN]
    assert len(pool._connections) == 1
    pooled = next(iter(pool._connections.values()))
    assert pooled.references == 2

    assert await hass.config_entries.async_unload(first.entry_id)
    await hass.async_block_till_done()
    assert len(pool._connections) == 1
    assert pooled.references == 1

    assert await hass.config_entries.async_unload(second.entry_id)
    await hass.async_block_till_done()
    assert not pool._connections


async def test_pool_closes_connection_on_last_release(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The connection pool only closes a shared connection on last release."""
    from custom_components.sunsynk.connection import ConnectionPool

    class FakeConnection:
        def __init__(self) -> None:
            self.closed = False

        async def close(self) -> None:
            self.closed = True

    created: list[FakeConnection] = []

    def _fake_open(*args, **kwargs):
        connection = FakeConnection()
        created.append(connection)
        return connection

    monkeypatch.setattr(
        "custom_components.sunsynk.connection.open_connection", _fake_open
    )
    pool = ConnectionPool()
    first = pool.acquire("tcp://inverter:502", timeout=3, message_spacing=0.05)
    second = pool.acquire("tcp://inverter:502", timeout=3, message_spacing=0.05)
    assert first is second
    assert len(created) == 1

    await pool.release("tcp://inverter:502")
    assert not created[0].closed
    await pool.release("tcp://inverter:502")
    assert created[0].closed

    pool.acquire("tcp://inverter:502", timeout=3, message_spacing=0.05)
    assert len(created) == 2


async def test_legacy_default_options_are_migrated(
    hass: HomeAssistant,
    fake_inverter: FakeHoldingUnit,
    make_entry,
) -> None:
    """Entries saved with old default groups gain PV1/PV2 and Prog settings."""
    from custom_components.sunsynk.const import (
        DEFAULT_SENSOR_GROUPS,
        LEGACY_DEFAULT_SENSOR_GROUPS,
    )

    entry = make_entry(
        version=1,
        options={
            CONF_SENSOR_GROUPS: list(LEGACY_DEFAULT_SENSOR_GROUPS),
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.version == 2
    assert entry.options[CONF_SENSOR_GROUPS] == list(DEFAULT_SENSOR_GROUPS)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.sunsynk_test_pv1_power") is not None
    assert hass.states.get("sensor.sunsynk_test_pv2_voltage") is not None
    assert hass.states.get("number.sunsynk_test_prog1_power") is not None
    assert hass.states.get("select.sunsynk_test_prog6_time") is not None


async def test_transient_read_failure_recovers_with_reconnect(
    hass: HomeAssistant,
    setup_entry,
    fake_inverter: FakeHoldingUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed read resets the connection and succeeds on the retry."""
    monkeypatch.setattr("custom_components.sunsynk.coordinator.RETRY_DELAY", 0)
    coordinator = setup_entry.runtime_data.coordinator
    original_disconnect = fake_inverter.disconnect

    async def _disconnect() -> None:
        await original_disconnect()
        fake_inverter.read_error = None

    fake_inverter.disconnect = _disconnect
    fake_inverter.read_error = TimeoutError("link dropped")
    fake_inverter.registers[184] = 66

    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert coordinator.last_update_success
    assert coordinator.connection_resets == 1
    assert fake_inverter.disconnect_calls == 1
    assert hass.states.get("sensor.sunsynk_test_battery_soc").state == "66"


async def test_partial_read_failure_keeps_available_sensors(
    hass: HomeAssistant,
    setup_entry,
    fake_inverter: FakeHoldingUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One failed register group does not take the whole inverter offline."""
    coordinator = setup_entry.runtime_data.coordinator
    original_read = fake_inverter.read_holding_registers

    async def _read(address: int, count: int) -> list[int]:
        if address <= 183 <= address + count - 1:
            raise TimeoutError("one group failed")
        return await original_read(address, count)

    monkeypatch.setattr(fake_inverter, "read_holding_registers", _read)
    fake_inverter.registers[184] = 77  # failed group: keep old value
    fake_inverter.registers[194] = 0  # successful group: update value

    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert coordinator.last_update_success
    assert coordinator.connection_resets == 1
    assert hass.states.get("sensor.sunsynk_test_battery_soc").state == "55"
    assert hass.states.get("binary_sensor.sunsynk_test_grid_connected").state == "off"


async def test_repeated_full_failure_resets_both_attempts(
    hass: HomeAssistant,
    setup_entry,
    fake_inverter: FakeHoldingUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Persistent failures reset on every attempt and mark entities unavailable."""
    monkeypatch.setattr("custom_components.sunsynk.coordinator.RETRY_DELAY", 0)
    coordinator = setup_entry.runtime_data.coordinator
    fake_inverter.read_error = TimeoutError("offline")

    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert not coordinator.last_update_success
    assert coordinator.connection_resets == 2
    assert fake_inverter.disconnect_calls == 2
    assert hass.states.get("sensor.sunsynk_test_battery_soc").state == "unavailable"


async def test_hanging_read_is_timed_out_and_retried(
    hass: HomeAssistant,
    setup_entry,
    fake_inverter: FakeHoldingUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An overall read timeout cancels a hung request and reconnects."""
    monkeypatch.setattr("custom_components.sunsynk.coordinator.RETRY_DELAY", 0)
    coordinator = setup_entry.runtime_data.coordinator
    coordinator._read_timeout = 0.05
    original_read = fake_inverter.read_holding_registers
    first = True

    async def _read(address: int, count: int) -> list[int]:
        nonlocal first
        if first:
            first = False
            await asyncio.sleep(10)
        return await original_read(address, count)

    monkeypatch.setattr(fake_inverter, "read_holding_registers", _read)
    fake_inverter.registers[184] = 88

    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert coordinator.last_update_success
    assert coordinator.connection_resets == 1
    assert hass.states.get("sensor.sunsynk_test_battery_soc").state == "88"
