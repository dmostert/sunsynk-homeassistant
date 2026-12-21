"""Tests for sensor definition selection and overrides."""

from __future__ import annotations

from sunsynk.rwsensors import NumberRWSensor
from sunsynk.sensors import Constant, PVDynamicTotalSensor

from custom_components.sunsynk.const import DEFAULT_SENSOR_GROUPS
from custom_components.sunsynk.inverter import InverterIdentity
from custom_components.sunsynk.sensor_setup import (
    build_sensor_config,
    parse_overrides,
)


def test_default_groups_and_hidden_dependencies() -> None:
    """Defaults include PV1/PV2, Prog1-6 settings and hidden dependencies."""
    config = build_sensor_config("single-phase", sensor_groups=DEFAULT_SENSOR_GROUPS)
    visible_ids = {sensor.id for sensor in config.visible}
    tracked_ids = {sensor.id for sensor in config.tracked}

    assert {"battery_soc", "battery_voltage", "pv_power", "fault"} <= visible_ids
    assert {
        "pv1_power",
        "pv1_voltage",
        "pv1_current",
        "pv2_power",
        "pv2_voltage",
        "pv2_current",
    } <= visible_ids
    assert {
        f"prog{prog}_{field}"
        for prog in range(1, 7)
        for field in ("time", "power", "capacity", "charge", "mode", "sell", "voltage")
    } <= visible_ids

    assert "rated_power" in tracked_ids
    assert "rated_power" not in visible_ids
    assert {
        "battery_low_capacity",
        "battery_low_voltage",
        "battery_float_voltage",
    } <= tracked_ids - visible_ids

    pv_total = next(
        sensor for sensor in config.visible if isinstance(sensor, PVDynamicTotalSensor)
    )
    assert len(pv_total.sources) == 2
    assert {source.id for source in pv_total.sources} == {
        "pv1_power",
        "pv2_power",
    }
    assert pv_total.address


def test_extra_sensors_and_rw_dependencies() -> None:
    """Selecting a writable sensor also tracks its min/max dependencies."""
    config = build_sensor_config(
        "single-phase",
        sensor_groups=[],
        extra_sensors="grid_trickle_feed_power, battery_soc",
    )
    visible_ids = {sensor.id for sensor in config.visible}
    tracked_ids = {sensor.id for sensor in config.tracked}

    assert visible_ids == {"grid_trickle_feed_power", "battery_soc"}
    assert tracked_ids == {"grid_trickle_feed_power", "battery_soc", "rated_power"}

    config = build_sensor_config(
        "single-phase",
        sensor_groups=[],
        extra_sensors="prog1_time",
    )
    tracked_ids = {sensor.id for sensor in config.tracked}
    assert {
        "prog1_time",
        "prog2_time",
        "prog3_time",
        "prog4_time",
        "prog5_time",
        "prog6_time",
    } <= tracked_ids


def test_all_group_excludes_constants_and_invalid_names() -> None:
    """All sensors can be selected without exposing constants."""
    config = build_sensor_config("single-phase", sensor_groups=["all"])
    assert config.visible
    assert all(not isinstance(sensor, Constant) for sensor in config.visible)
    assert len(config.visible) == len(config.tracked)


def test_overrides_are_applied_to_a_copy() -> None:
    """Sensor overrides change only the returned definitions."""
    first = build_sensor_config(
        "single-phase",
        sensor_groups=["energy_management"],
        sensor_overrides="battery_soc.factor=0.5\n# comment\nbad line",
    )
    second = build_sensor_config("single-phase", sensor_groups=["energy_management"])
    first_soc = first.definitions.all["battery_soc"]
    second_soc = second.definitions.all["battery_soc"]
    assert first_soc.factor == 0.5
    assert second_soc.factor == 1

    assert parse_overrides("a.factor=0.1, b.max=-5\n c=bad") == {
        "a.factor": 0.1,
        "b.max": -5,
    }


def test_number_with_sensor_bounds_adds_dependency() -> None:
    """A number minimum that references another sensor gets tracked."""
    config = build_sensor_config(
        "single-phase",
        sensor_groups=[],
        extra_sensors="prog1_capacity",
    )
    visible_ids = {sensor.id for sensor in config.visible}
    tracked_ids = {sensor.id for sensor in config.tracked}
    assert visible_ids == {"prog1_capacity"}
    assert "battery_low_capacity" in tracked_ids
    sensor = next(
        sensor for sensor in config.visible if isinstance(sensor, NumberRWSensor)
    )
    assert sensor.id == "prog1_capacity"


def test_auto_profile_suggestion() -> None:
    """Device type codes map to the library suggested profile."""
    assert (
        InverterIdentity(0x103, "Single-phase hybrid", "1.2", "1").suggested_profile
        == "single-phase"
    )
    assert (
        InverterIdentity(
            0x601, "High-voltage three-phase hybrid", "1.2", "2"
        ).suggested_profile
        == "three-phase-hv"
    )
    assert (
        InverterIdentity(0x999, "Unknown", "1.2", "3").suggested_profile
        == "single-phase"
    )
