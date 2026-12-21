"""Text platform for the Sunsynk integration."""

from __future__ import annotations

from homeassistant.components.text import TextEntity, TextMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from sunsynk.rwsensors import (
    NumberRWSensor,
    RWSensor,
    SelectRWSensor,
    SwitchRWSensor,
    SwitchRWSensor0,
    SystemTimeRWSensor,
    TimeRWSensor,
)

from .coordinator import SunsynkCoordinator
from .entity import SunsynkEntity


class SunsynkText(SunsynkEntity, TextEntity):
    """A writable text setting such as the inverter date and time."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = TextMode.TEXT

    def __init__(self, coordinator: SunsynkCoordinator, sensor: RWSensor) -> None:
        """Initialise the text entity."""
        super().__init__(coordinator, sensor)
        self._attr_native_min = 0
        if isinstance(sensor, SystemTimeRWSensor):
            self._attr_native_max = 19
            self._attr_icon = "mdi:clock-outline"
        else:
            self._attr_native_max = 255

    @property
    def native_value(self) -> str | None:
        """Return the current text value."""
        value = self.sensor_value
        if value is None:
            return None
        return str(value)

    async def async_set_value(self, value: str) -> None:
        """Write a value to the inverter."""
        await self.coordinator.async_write_sensor(self.sensor, value)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sunsynk text entities from a config entry."""
    coordinator: SunsynkCoordinator = entry.runtime_data.coordinator
    async_add_entities(
        SunsynkText(coordinator, sensor)
        for sensor in coordinator.visible_sensors
        if isinstance(sensor, RWSensor)
        and not isinstance(
            sensor,
            (
                NumberRWSensor,
                SelectRWSensor,
                SwitchRWSensor,
                SwitchRWSensor0,
                TimeRWSensor,
            ),
        )
    )
