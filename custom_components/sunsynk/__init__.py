"""The Sunsynk integration for Home Assistant."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr

from sunsynk.definitions import ALL_DEFS
from sunsynk.state import InverterState

from .connection import ConnectionPool
from .const import (
    CONF_BAUDRATE,
    CONF_EXTRA_SENSORS,
    CONF_MESSAGE_SPACING,
    CONF_SENSOR_DEFINITIONS,
    CONF_SENSOR_GROUPS,
    CONF_SENSOR_OVERRIDES,
    CONF_TIMEOUT,
    DEFAULT_BAUDRATE,
    DEFAULT_MESSAGE_SPACING,
    DEFAULT_SENSOR_GROUPS,
    DEFAULT_TIMEOUT,
    DOMAIN,
    LEGACY_DEFAULT_SENSOR_GROUPS,
    PLATFORMS,
    SENSOR_DEFINITIONS_AUTO,
)
from .coordinator import SunsynkCoordinator
from .inverter import (
    InverterIdentity,
    async_identify,
    build_port_url,
    build_sunsynk,
    is_solarman_data,
)
from .sensor_setup import build_sensor_config

_LOGGER = logging.getLogger(__name__)

__all__ = [
    "DOMAIN",
    "PLATFORMS",
    "async_migrate_entry",
    "async_setup_entry",
    "async_unload_entry",
]


@dataclass(slots=True)
class SunsynkRuntimeData:
    """Runtime data stored on a config entry."""

    coordinator: SunsynkCoordinator


def _get_pool(hass: HomeAssistant) -> ConnectionPool:
    """Return the connection pool stored in hass.data."""
    pool = hass.data.get(DOMAIN)
    if not isinstance(pool, ConnectionPool):
        pool = ConnectionPool()
        hass.data[DOMAIN] = pool
    return pool


def _resolve_profile(requested: str, identity: InverterIdentity) -> str:
    """Resolve the configured sensor profile, auto-detecting if requested."""
    if requested in ALL_DEFS:
        return requested
    if requested != SENSOR_DEFINITIONS_AUTO:
        _LOGGER.warning(
            "Unknown sensor definitions profile %r; using auto-detected %s",
            requested,
            identity.suggested_profile,
        )
    return identity.suggested_profile


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate old config entries to the current schema."""
    if entry.version > 2:
        _LOGGER.error(
            "Cannot downgrade Sunsynk config entry from version %s", entry.version
        )
        return False

    if entry.version < 2:
        options = dict(entry.options)
        if options.get(CONF_SENSOR_GROUPS) == LEGACY_DEFAULT_SENSOR_GROUPS:
            options[CONF_SENSOR_GROUPS] = list(DEFAULT_SENSOR_GROUPS)
        hass.config_entries.async_update_entry(entry, options=options, version=2)
        _LOGGER.debug("Migrated Sunsynk config entry to version 2")

    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Sunsynk from a config entry."""
    data = entry.data
    options = entry.options
    pool = _get_pool(hass) if not is_solarman_data(data) else None
    port = build_port_url(data)
    pool_key: str | None = None
    solarman_unit = None
    released = False

    try:
        if pool is not None:
            timeout = int(options.get(CONF_TIMEOUT, DEFAULT_TIMEOUT))
            message_spacing = float(
                options.get(CONF_MESSAGE_SPACING, DEFAULT_MESSAGE_SPACING)
            )
            baudrate = int(data.get(CONF_BAUDRATE, DEFAULT_BAUDRATE))
            connection = pool.acquire(
                port,
                timeout=timeout,
                message_spacing=message_spacing,
                baudrate=baudrate,
            )
            pool_key = port
            sunsynk = build_sunsynk(data, options, connection=connection)
        else:
            sunsynk = build_sunsynk(data, options)
            solarman_unit = getattr(sunsynk.unit, "disconnect", None)
    except Exception as err:
        if pool is not None and pool_key is not None:
            await pool.release(pool_key)
        raise ConfigEntryNotReady(
            f"Unable to configure inverter connection: {err}"
        ) from err

    async def _release() -> None:
        nonlocal released
        if released:
            return
        released = True
        if pool is not None and pool_key is not None:
            await pool.release(pool_key)
        if solarman_unit is not None:
            try:
                await solarman_unit()
            except Exception as err:  # pragma: no cover - best effort cleanup
                _LOGGER.debug("Error closing Solarman connection: %s", err)

    entry.async_on_unload(_release)

    try:
        await sunsynk.connect()
        identity = await async_identify(sunsynk)
    except Exception as err:
        await _release()
        raise ConfigEntryNotReady(f"Unable to connect to inverter: {err}") from err

    requested_profile = str(
        options.get(CONF_SENSOR_DEFINITIONS, SENSOR_DEFINITIONS_AUTO)
    )
    profile = _resolve_profile(requested_profile, identity)

    try:
        sensor_config = build_sensor_config(
            profile,
            sensor_groups=options.get(CONF_SENSOR_GROUPS, DEFAULT_SENSOR_GROUPS),
            extra_sensors=options.get(CONF_EXTRA_SENSORS, ""),
            sensor_overrides=options.get(CONF_SENSOR_OVERRIDES, ""),
        )
    except Exception as err:
        await _release()
        raise ConfigEntryNotReady(
            f"Unable to load sensor definitions for {profile}: {err}"
        ) from err

    state = InverterState()
    for sensor in sensor_config.tracked:
        state.track(sensor)
    sunsynk.state = state

    coordinator = SunsynkCoordinator(
        hass,
        entry,
        sunsynk,
        sensor_config.tracked,
        sensor_config.visible,
        state,
        identity,
        sensor_config.profile,
    )

    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        await _release()
        raise

    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, coordinator.serial)},
        name=entry.title,
        manufacturer=coordinator.manufacturer,
        model=identity.device_type,
        serial_number=identity.serial or None,
    )

    entry.runtime_data = SunsynkRuntimeData(coordinator=coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a Sunsynk config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        entry.runtime_data = None
    return unloaded


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the entry when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)
