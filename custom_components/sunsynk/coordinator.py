"""Data update coordinator for the Sunsynk integration."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from sunsynk import RWSensor, Sensor, Sunsynk, ValType
from sunsynk.helpers import patch_bitmask
from sunsynk.state import InverterState

from .const import (
    CONF_MANUFACTURER,
    CONF_NUMBER_MODE,
    CONF_PROG_TIME_INTERVAL,
    CONF_UPDATE_INTERVAL,
    DEFAULT_MANUFACTURER,
    DEFAULT_NUMBER_MODE,
    DEFAULT_PROG_TIME_INTERVAL,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
)
from .inverter import InverterIdentity

_LOGGER = logging.getLogger(__name__)


class SunsynkCoordinator(DataUpdateCoordinator[dict[Sensor, ValType]]):
    """Poll an inverter and coordinate writes."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        sunsynk: Sunsynk,
        sensors: list[Sensor],
        visible_sensors: list[Sensor],
        state: InverterState,
        identity: InverterIdentity,
        profile: str,
    ) -> None:
        """Initialise the coordinator."""
        self.entry = entry
        self.sunsynk = sunsynk
        self.sensors = sensors
        self.visible_sensors = visible_sensors
        self.state = state
        self.identity = identity
        self.profile = profile
        self.serial = identity.serial or entry.entry_id
        self._io_lock = asyncio.Lock()

        options = entry.options
        self.number_mode = str(options.get(CONF_NUMBER_MODE, DEFAULT_NUMBER_MODE))
        self.prog_time_interval = int(
            options.get(CONF_PROG_TIME_INTERVAL, DEFAULT_PROG_TIME_INTERVAL)
        )
        update_interval = int(
            options.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL)
        )

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} {entry.title}",
            update_interval=timedelta(seconds=update_interval),
            config_entry=entry,
        )

    @property
    def manufacturer(self) -> str:
        """Return the configured manufacturer name."""
        return str(
            self.entry.options.get(CONF_MANUFACTURER, DEFAULT_MANUFACTURER)
            or DEFAULT_MANUFACTURER
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return device information for this inverter."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.serial)},
            name=self.entry.title,
            manufacturer=self.manufacturer,
            model=self.identity.device_type,
            serial_number=self.identity.serial or None,
        )

    async def _async_update_data(self) -> dict[Sensor, ValType]:
        """Read all tracked sensors from the inverter."""
        async with self._io_lock:
            try:
                await self.sunsynk.connect()
                await self.sunsynk.read_sensors(self.sensors)
            except Exception as err:
                raise UpdateFailed(
                    f"Error communicating with inverter {self.entry.title}: {err}"
                ) from err
            return dict(self.state.values)

    def _expected_registers(self, sensor: RWSensor, value: ValType) -> dict[int, int]:
        """Return the register values expected after writing ``value``."""
        regs = sensor.value_to_reg(value, self.state)
        if sensor.bitmask:
            address = sensor.address[0]
            old = self.state.registers.get(address, 0)
            return {address: patch_bitmask(old, regs[0], sensor.bitmask)}
        return {address: reg for address, reg in zip(sensor.address, regs, strict=True)}

    def _write_applied(self, sensor: RWSensor, expected: dict[int, int]) -> bool:
        """Return True when all affected registers match ``expected``."""
        return all(
            self.state.registers.get(address) == reg
            for address, reg in expected.items()
        )

    async def async_write_sensor(self, sensor: RWSensor, value: ValType) -> None:
        """Write a value to the inverter and refresh the affected sensors."""
        async with self._io_lock:
            try:
                expected = self._expected_registers(sensor, value)
                already_matches = self._write_applied(sensor, expected)
                await self.sunsynk.connect()
                await self.sunsynk.write_sensor(sensor, value)
            except Exception as err:
                detail = str(err).strip() or type(err).__name__
                raise HomeAssistantError(
                    f"Failed to set {sensor.name} to {value}: {detail}"
                ) from err

            # Give the inverter a moment to apply the write, then read the
            # sensor back. Sunsynk.write_sensor updates raw registers only,
            # and released versions may ignore a failed low-level write.
            await asyncio.sleep(0.05)
            verified = True
            try:
                await self.sunsynk.read_sensors([sensor])
                if not self._write_applied(sensor, expected):
                    await asyncio.sleep(0.1)
                    await self.sunsynk.read_sensors([sensor])
                verified = self._write_applied(sensor, expected)
            except Exception as err:
                _LOGGER.warning(
                    "Wrote %s=%s but could not read it back: %s",
                    sensor.name,
                    value,
                    err,
                )
            if not verified and not already_matches:
                data = dict(self.state.values)
                self.async_set_updated_data(data)
                raise HomeAssistantError(
                    f"Failed to set {sensor.name} to {value}: the inverter "
                    "did not apply the value"
                )
            data = dict(self.state.values)

        self.async_set_updated_data(data)
