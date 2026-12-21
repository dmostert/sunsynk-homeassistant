"""Select platform for the Sunsynk integration."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from sunsynk.rwsensors import (
    SelectRWSensor,
    SwitchRWSensor0,
    TimeRWSensor,
)

from .coordinator import SunsynkCoordinator
from .entity import SunsynkEntity, rw_icon_for


class SunsynkSelect(SunsynkEntity, SelectEntity):
    """A writable inverter selection setting."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self, coordinator: SunsynkCoordinator, sensor: SelectRWSensor | TimeRWSensor
    ) -> None:
        """Initialise the select entity."""
        super().__init__(coordinator, sensor)
        if isinstance(sensor, TimeRWSensor):
            self._attr_icon = "mdi:clock"
        else:
            self._attr_icon = rw_icon_for(sensor)

    @property
    def options(self) -> list[str]:
        """Return the available options."""
        if isinstance(self.sensor, TimeRWSensor):
            return self.sensor.available_values(
                self.coordinator.prog_time_interval, self.coordinator.state
            )
        assert isinstance(self.sensor, SelectRWSensor)
        return self.sensor.available_values()

    @property
    def current_option(self) -> str | None:
        """Return the currently selected option."""
        value = self.sensor_value
        if isinstance(value, str) and value in self.options:
            return value
        return None

    async def async_select_option(self, option: str) -> None:
        """Select an option on the inverter."""
        await self.coordinator.async_write_sensor(self.sensor, option)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sunsynk selects from a config entry."""
    coordinator: SunsynkCoordinator = entry.runtime_data.coordinator
    async_add_entities(
        SunsynkSelect(coordinator, sensor)
        for sensor in coordinator.visible_sensors
        if isinstance(sensor, (SelectRWSensor, TimeRWSensor))
        and not isinstance(sensor, SwitchRWSensor0)
    )
