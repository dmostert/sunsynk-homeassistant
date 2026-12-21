"""Switch platform for the Sunsynk integration."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from sunsynk.rwsensors import SwitchRWSensor, SwitchRWSensor0

from .coordinator import SunsynkCoordinator
from .entity import SunsynkEntity, rw_icon_for

SWITCH_TYPES = (SwitchRWSensor, SwitchRWSensor0)


class SunsynkSwitch(SunsynkEntity, SwitchEntity):
    """A writable inverter switch."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, coordinator: SunsynkCoordinator, sensor: SwitchRWSensor | SwitchRWSensor0
    ) -> None:
        """Initialise the switch entity."""
        super().__init__(coordinator, sensor)
        self._attr_icon = rw_icon_for(sensor)

    @property
    def is_on(self) -> bool | None:
        """Return the switch state."""
        value = self.sensor_value
        if value is None:
            return None
        if isinstance(value, str):
            return value.upper() in {"ON", "1", "TRUE", "YES"}
        return bool(value)

    async def async_turn_on(self, **kwargs) -> None:
        """Turn the switch on."""
        await self.coordinator.async_write_sensor(self.sensor, "ON")

    async def async_turn_off(self, **kwargs) -> None:
        """Turn the switch off."""
        await self.coordinator.async_write_sensor(self.sensor, "OFF")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sunsynk switches from a config entry."""
    coordinator: SunsynkCoordinator = entry.runtime_data.coordinator
    async_add_entities(
        SunsynkSwitch(coordinator, sensor)
        for sensor in coordinator.visible_sensors
        if isinstance(sensor, SWITCH_TYPES)
    )
