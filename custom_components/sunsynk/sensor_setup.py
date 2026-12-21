"""Build the tracked and visible sensor sets for a config entry."""

from __future__ import annotations

import logging
import re
from collections import deque
from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from sunsynk.definitions import import_defs
from sunsynk.helpers import slug
from sunsynk.rwsensors import RWSensor
from sunsynk.sensors import (
    Constant,
    PVDynamicTotalSensor,
    Sensor,
    SensorDefinitions,
    ensure_slugs,
)

_LOGGER = logging.getLogger(__name__)

SENSOR_GROUPS: dict[str, list[str]] = {
    "energy_management": [
        "total_battery_charge",
        "total_battery_discharge",
        "total_grid_export",
        "total_grid_import",
        "total_pv_energy",
    ],
    "power_flow_card": [
        "aux_power",
        "battery_1_soc",
        "battery_1_voltage",
        "battery_current",
        "battery_power",
        "battery_soc",
        "battery_voltage",
        "day_battery_charge",
        "day_battery_discharge",
        "day_grid_export",
        "day_grid_import",
        "day_load_energy",
        "day_pv_energy",
        "essential_power",
        "grid_connected",
        "grid_ct_power",
        "grid_frequency",
        "grid_l1_power",
        "grid_l2_power",
        "grid_l3_power",
        "grid_power",
        "grid_voltage",
        "grid_current",
        "inverter_current",
        "inverter_power",
        "inverter_voltage",
        "load_frequency",
        "load_power",
        "load_l1_power",
        "load_l2_power",
        "load_l3_power",
        "load_l1_voltage",
        "load_l2_voltage",
        "load_l3_voltage",
        "non_essential_power",
        "overall_state",
        "priority_load",
        "pv_power",
        "use_timer",
    ],
    "settings": [
        "export_limit_power",
        "grid_charge_enabled",
        "load_limit",
        "solar_export",
        "use_timer",
        *[
            f"prog{prog}_{field}"
            for prog in range(1, 7)
            for field in (
                "capacity",
                "charge",
                "mode",
                "power",
                "sell",
                "time",
                "voltage",
            )
        ],
    ],
    "advanced": [
        "battery_capacity_current",
        "battery_charge_efficiency",
        "battery_low_capacity",
        "battery_max_charge_current",
        "battery_max_discharge_current",
        "battery_resistance",
        "battery_restart_capacity",
        "battery_shutdown_capacity",
        "battery_type",
        "battery_wake_up",
        "configured_grid_frequency",
        "configured_grid_phases",
        "date_time",
        "grid_charge_battery_current",
        "grid_charge_start_battery_soc",
        "grid_charge_start_battery_voltage",
        "grid_standard",
        "track_grid_phase",
        "ups_delay_time",
    ],
    "generator": [
        "gen_signal_on",
        "force_on_generator_as_load_function",
        "generator_connected_to_grid_input",
        "generator_charge_battery_current",
        "generator_charge_enabled",
        "generator_charge_start_battery_soc",
        "generator_charge_start_battery_voltage",
        "generator_cooling_time",
        "generator_max_operating_time",
        "generator_off_soc",
        "generator_on_soc",
        "generator_port_usage",
        "min_pv_power_for_gen_start",
    ],
    "diagnostics": [
        "battery_bms_alarm_flag",
        "battery_bms_fault_flag",
        "battery_bms_soh",
        "battery_current",
        "battery_power",
        "battery_soc",
        "battery_temperature",
        "battery_voltage",
        "dc_transformer_temperature",
        "fan_warning",
        "fault",
        "grid_l1_voltage",
        "grid_l2_voltage",
        "grid_l3_voltage",
        "grid_phase_warning",
        "grid_relay_status",
        "grid_voltage",
        "inverter_l1_power",
        "inverter_l2_power",
        "inverter_l3_power",
        "inverter_relay_status",
        "lithium_battery_loss_warning",
        "parallel_communication_quality_warning",
        "radiator_temperature",
    ],
    "battery": [
        "battery_absorption_voltage",
        "battery_capacity_current",
        "battery_charge_efficiency",
        "battery_equalization_days",
        "battery_equalization_hours",
        "battery_equalization_voltage",
        "battery_float_voltage",
        "battery_low_capacity",
        "battery_low_voltage",
        "battery_max_charge_current",
        "battery_max_discharge_current",
        "battery_resistance",
        "battery_restart_capacity",
        "battery_restart_voltage",
        "battery_shutdown_capacity",
        "battery_shutdown_voltage",
        "battery_type",
        "battery_wake_up",
        "parallel_bat1_bat2",
    ],
    "parallel": [
        "parallel_enable",
        "parallel_mode",
        "parallel_phase",
        "parallel_modbus_sn",
    ],
    "ups": [
        "ups_delay_time",
        "ups_load_l1_power",
        "ups_load_l2_power",
        "ups_load_l3_power",
        "ups_load_total_power",
    ],
    **{
        f"pv{n}": [f"pv{n}_power", f"pv{n}_current", f"pv{n}_voltage"]
        for n in range(1, 9)
    },
}

GROUP_LABELS: dict[str, str] = {
    "energy_management": "Energy management",
    "power_flow_card": "Power flow card",
    "settings": "Settings",
    "advanced": "Advanced settings",
    "generator": "Generator",
    "diagnostics": "Diagnostics",
    "battery": "Battery settings",
    "parallel": "Parallel",
    "ups": "UPS",
    "pv1": "PV1 (MPPT 1)",
    "pv2": "PV2 (MPPT 2)",
    "pv3": "PV3 (MPPT 3)",
    "pv4": "PV4 (MPPT 4)",
    "pv5": "PV5 (MPPT 5)",
    "pv6": "PV6 (MPPT 6)",
    "pv7": "PV7 (MPPT 7)",
    "pv8": "PV8 (MPPT 8)",
    "all": "All sensors",
}

SENSOR_GROUP_SELECT_OPTIONS: dict[str, str] = {
    **{key: GROUP_LABELS[key] for key in SENSOR_GROUPS},
    "all": GROUP_LABELS["all"],
}


@dataclass(slots=True)
class SensorConfig:
    """Sensors to expose and poll for an inverter."""

    visible: list[Sensor]
    tracked: list[Sensor]
    definitions: SensorDefinitions
    profile: str


def parse_overrides(text: str | dict[str, Any] | None) -> dict[str, int | float]:
    """Parse sensor override lines (``sensor.attribute=value``)."""
    overrides: dict[str, int | float] = {}
    if not text:
        return overrides
    if isinstance(text, dict):
        for key, val in text.items():
            parsed = _parse_override_value(str(val))
            if parsed is not None:
                overrides[str(key).strip()] = parsed
        return overrides

    for raw_line in str(text).replace(",", "\n").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, raw_value = line.partition("=")
        if not sep:
            _LOGGER.warning("Ignoring invalid sensor override (missing '='): %s", line)
            continue
        parsed = _parse_override_value(raw_value.strip())
        if parsed is None:
            _LOGGER.warning("Ignoring invalid sensor override value: %s", line)
            continue
        overrides[key.strip()] = parsed
    return overrides


def _parse_override_value(value: str) -> int | float | None:
    """Convert an override value to an int or float."""
    value = value.strip()
    try:
        return int(value)
    except ValueError:
        try:
            return float(value)
        except ValueError:
            return None


def _iter_sensors(
    definitions: SensorDefinitions,
    names: list[str],
    *,
    warn: bool = True,
    seen_groups: set[str] | None = None,
) -> list[Sensor]:
    """Resolve names (individual sensors and groups) to sensor definitions."""
    seen_groups = seen_groups if seen_groups is not None else set()
    result: list[Sensor] = []

    for raw_name in names:
        raw_name = str(raw_name).strip()
        if not raw_name:
            continue
        name = slug(raw_name)

        if name in SENSOR_GROUPS or name == "all":
            if name in seen_groups:
                continue
            seen_groups.add(name)
            if name == "all":
                alias_ids = {
                    alias
                    for sensor in definitions.all.values()
                    for alias in ensure_slugs(sensor.alias)
                }
                group_names = [key for key in definitions.all if key not in alias_ids]
            else:
                group_names = SENSOR_GROUPS[name]
            result.extend(
                _iter_sensors(
                    definitions,
                    group_names,
                    warn=False,
                    seen_groups=seen_groups,
                )
            )
            continue

        if name in definitions.deprecated:
            if warn:
                _LOGGER.warning(
                    "Sensor %s is deprecated; use %s instead",
                    name,
                    definitions.deprecated[name],
                )
            continue

        sensor = definitions.all.get(name)
        if isinstance(sensor, Constant):
            continue
        if not isinstance(sensor, Sensor):
            if warn:
                _LOGGER.warning("Unknown sensor or group specified: %s", name)
            continue
        result.append(sensor)

    return result


def _split_extra_sensors(extra_sensors: str | list[str] | None) -> list[str]:
    """Split extra sensor names on commas or whitespace."""
    if not extra_sensors:
        return []
    if isinstance(extra_sensors, list):
        raw_text = ",".join(str(item) for item in extra_sensors)
    else:
        raw_text = str(extra_sensors)
    return [part for part in re.split(r"[\s,]+", raw_text) if part]


def build_sensor_config(
    profile: str,
    *,
    sensor_groups: list[str] | str | None = None,
    extra_sensors: str | list[str] | None = None,
    sensor_overrides: str | dict[str, Any] | None = None,
) -> SensorConfig:
    """Load definitions and resolve visible and hidden dependency sensors."""
    definitions = deepcopy(import_defs(profile))
    overrides = parse_overrides(sensor_overrides)
    if overrides:
        definitions.override(overrides)

    if isinstance(sensor_groups, str):
        groups = [sensor_groups]
    elif sensor_groups is None:
        groups = []
    else:
        groups = list(sensor_groups)
    names = [*groups, *_split_extra_sensors(extra_sensors)]

    selected = _iter_sensors(definitions, names)
    visible_by_id: dict[str, Sensor] = {}
    for sensor in selected:
        visible_by_id.setdefault(sensor.id, sensor)
    visible = list(visible_by_id.values())

    # Track startup sensors and hidden dependencies as other sensors depend on
    # them (dynamic number min/max, PV total, time bounds).
    tracked_by_id: dict[str, Sensor] = dict(visible_by_id)

    def _track_hidden(sensor: Sensor) -> bool:
        if sensor.id in tracked_by_id:
            return False
        tracked_by_id[sensor.id] = sensor
        return True

    if "rated_power" in definitions.all:
        _track_hidden(definitions.rated_power)

    queue: deque[Sensor] = deque()
    configured = set(visible)
    for sensor in visible:
        if isinstance(sensor, PVDynamicTotalSensor):
            for dependency in sensor.resolve(definitions.all, configured):
                if _track_hidden(dependency):
                    queue.append(dependency)
        if isinstance(sensor, RWSensor):
            queue.append(sensor)

    processed: set[str] = set()
    while queue:
        sensor = queue.popleft()
        if sensor.id in processed:
            continue
        processed.add(sensor.id)
        if not isinstance(sensor, RWSensor):
            continue
        for dependency in sensor.dependencies:
            _track_hidden(dependency)
            if dependency.id not in processed:
                queue.append(dependency)

    tracked = list(tracked_by_id.values())
    return SensorConfig(
        visible=visible,
        tracked=tracked,
        definitions=definitions,
        profile=profile,
    )
