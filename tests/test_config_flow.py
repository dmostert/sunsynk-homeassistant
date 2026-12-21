"""Tests for the Sunsynk config and options flow."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from custom_components.sunsynk.const import (
    CONF_ALLOW_GAP,
    CONF_BATCH_SIZE,
    CONF_BAUDRATE,
    CONF_CONNECTION_TYPE,
    CONF_DEVICE,
    CONF_DEVICE_TYPE,
    CONF_DONGLE_SERIAL_NUMBER,
    CONF_EXTRA_SENSORS,
    CONF_HOST,
    CONF_MANUFACTURER,
    CONF_MESSAGE_SPACING,
    CONF_MODBUS_ID,
    CONF_NAME,
    CONF_NUMBER_MODE,
    CONF_PORT,
    CONF_PROG_TIME_INTERVAL,
    CONF_PROTOCOL,
    CONF_READ_ATTEMPTS,
    CONF_SENSOR_DEFINITIONS,
    CONF_SENSOR_GROUPS,
    CONF_SENSOR_OVERRIDES,
    CONF_SERIAL,
    CONF_TIMEOUT,
    CONF_UPDATE_INTERVAL,
    CONNECTION_SERIAL,
    CONNECTION_SOLARMAN,
    CONNECTION_TCP,
    DOMAIN,
)
from custom_components.sunsynk.inverter import InverterError

from .conftest import TEST_IDENTITY

STRINGS = json.loads(
    (
        Path(__file__).resolve().parents[1] / "custom_components/sunsynk/strings.json"
    ).read_text()
)


def _menu_keys(result: dict) -> set[str]:
    return {
        option["value"] if isinstance(option, dict) else option
        for option in result["menu_options"]
    }


async def _start(hass: HomeAssistant) -> dict:
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})


async def _choose(hass: HomeAssistant, flow_id: str, step: str) -> dict:
    return await hass.config_entries.flow.async_configure(
        flow_id, {"next_step_id": step}
    )


@pytest.fixture
def probe(monkeypatch: pytest.MonkeyPatch):
    """Patch the config flow's inverter probe helper."""
    state: dict[str, Any] = {"result": TEST_IDENTITY, "error": None, "calls": []}

    async def _probe(data: dict[str, Any]):
        state["calls"].append(data)
        if state["error"] is not None:
            raise state["error"]
        return state["result"]

    monkeypatch.setattr("custom_components.sunsynk.config_flow.async_probe", _probe)
    return state


def test_translations_cover_menu_and_options() -> None:
    """All flow menu entries and option fields have translations."""
    menu = STRINGS["config"]["step"]["user"]["menu_options"]
    assert set(menu) == {CONNECTION_TCP, CONNECTION_SERIAL, CONNECTION_SOLARMAN}
    assert all(menu.values())

    for step in (CONNECTION_TCP, CONNECTION_SERIAL, CONNECTION_SOLARMAN):
        assert STRINGS["config"]["step"][step]["title"]
    option_fields = STRINGS["options"]["step"]["init"]["data"]
    assert {
        CONF_UPDATE_INTERVAL,
        CONF_SENSOR_GROUPS,
        CONF_EXTRA_SENSORS,
        CONF_SENSOR_DEFINITIONS,
        CONF_SENSOR_OVERRIDES,
        CONF_TIMEOUT,
        CONF_READ_ATTEMPTS,
        CONF_ALLOW_GAP,
        CONF_BATCH_SIZE,
        CONF_MESSAGE_SPACING,
        CONF_PROG_TIME_INTERVAL,
        CONF_NUMBER_MODE,
        CONF_MANUFACTURER,
    } <= set(option_fields)


async def test_user_menu(hass: HomeAssistant) -> None:
    """The first step offers all three connection methods."""
    result = await _start(hass)
    assert result["type"] == "menu"
    assert result["step_id"] == "user"
    assert _menu_keys(result) == {
        CONNECTION_TCP,
        CONNECTION_SERIAL,
        CONNECTION_SOLARMAN,
    }


@pytest.mark.parametrize(
    ("step", "user_input", "expected_data"),
    [
        (
            CONNECTION_TCP,
            {
                CONF_NAME: "",
                CONF_HOST: "inverter.local",
                CONF_PORT: 502,
                CONF_MODBUS_ID: 2,
            },
            {
                CONF_CONNECTION_TYPE: CONNECTION_TCP,
                CONF_HOST: "inverter.local",
                CONF_PORT: 502,
                CONF_MODBUS_ID: 2,
            },
        ),
        (
            CONNECTION_SERIAL,
            {
                CONF_NAME: "Garage inverter",
                CONF_DEVICE: "/dev/ttyUSB0",
                CONF_BAUDRATE: 9600,
                CONF_MODBUS_ID: 1,
            },
            {
                CONF_CONNECTION_TYPE: CONNECTION_SERIAL,
                CONF_DEVICE: "/dev/ttyUSB0",
                CONF_BAUDRATE: 9600,
                CONF_MODBUS_ID: 1,
            },
        ),
        (
            CONNECTION_SOLARMAN,
            {
                CONF_NAME: "",
                CONF_HOST: "192.168.1.50",
                CONF_PORT: 8899,
                CONF_DONGLE_SERIAL_NUMBER: 123456,
                CONF_MODBUS_ID: 1,
            },
            {
                CONF_CONNECTION_TYPE: CONNECTION_SOLARMAN,
                CONF_HOST: "192.168.1.50",
                CONF_PORT: 8899,
                CONF_DONGLE_SERIAL_NUMBER: 123456,
                CONF_MODBUS_ID: 1,
            },
        ),
    ],
)
async def test_connection_flow_success(
    hass: HomeAssistant,
    probe: dict[str, Any],
    fake_inverter,
    step: str,
    user_input: dict[str, Any],
    expected_data: dict[str, Any],
) -> None:
    """A valid connection configuration creates an entry."""
    result = await _start(hass)
    result = await _choose(hass, result["flow_id"], step)
    assert result["type"] == "form"
    assert result["step_id"] == step

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input
    )
    assert result["type"] == "create_entry"

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.unique_id == TEST_IDENTITY.serial
    assert entry.title == (user_input[CONF_NAME] or f"Sunsynk {TEST_IDENTITY.serial}")
    for key, value in expected_data.items():
        assert entry.data[key] == value
    assert entry.data[CONF_SERIAL] == TEST_IDENTITY.serial
    assert entry.data[CONF_DEVICE_TYPE] == TEST_IDENTITY.device_type
    assert entry.data[CONF_PROTOCOL] == TEST_IDENTITY.protocol


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (InverterError("no response"), "cannot_connect"),
        (RuntimeError("unexpected"), "unknown"),
    ],
)
async def test_connection_flow_errors(
    hass: HomeAssistant,
    probe: dict[str, Any],
    error: Exception,
    expected: str,
) -> None:
    """Connection problems are reported on the form."""
    probe["error"] = error
    result = await _start(hass)
    result = await _choose(hass, result["flow_id"], CONNECTION_TCP)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_NAME: "",
            CONF_HOST: "inverter.local",
            CONF_PORT: 502,
            CONF_MODBUS_ID: 1,
        },
    )
    assert result["type"] == "form"
    assert result["errors"] == {"base": expected}
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_connection_flow_already_configured(
    hass: HomeAssistant, probe: dict[str, Any], config_entry
) -> None:
    """An inverter with the same serial number is rejected."""
    config_entry.add_to_hass(hass)
    result = await _start(hass)
    result = await _choose(hass, result["flow_id"], CONNECTION_TCP)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_NAME: "",
            CONF_HOST: "inverter.local",
            CONF_PORT: 502,
            CONF_MODBUS_ID: 1,
        },
    )
    assert result["type"] == "abort"
    assert result["reason"] == "already_configured"


async def test_options_flow(
    hass: HomeAssistant,
    fake_inverter,
    setup_entry,
) -> None:
    """The options flow stores the chosen options and reloads the entry."""
    result = await hass.config_entries.options.async_init(setup_entry.entry_id)
    assert result["type"] == "form"
    assert result["step_id"] == "init"

    new_options = {
        CONF_UPDATE_INTERVAL: 60,
        CONF_SENSOR_GROUPS: ["power_flow_card"],
        CONF_EXTRA_SENSORS: "battery_soc, load_limit",
        CONF_SENSOR_DEFINITIONS: "single-phase",
        CONF_SENSOR_OVERRIDES: "battery_soc.factor=1",
        CONF_TIMEOUT: 2,
        CONF_READ_ATTEMPTS: 2,
        CONF_ALLOW_GAP: 3,
        CONF_BATCH_SIZE: 25,
        CONF_MESSAGE_SPACING: 0.1,
        CONF_PROG_TIME_INTERVAL: 30,
        CONF_NUMBER_MODE: "slider",
        CONF_MANUFACTURER: "Deye",
    }
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], new_options
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()

    for key, value in new_options.items():
        assert setup_entry.options[key] == value
    assert setup_entry.state is ConfigEntryState.LOADED
