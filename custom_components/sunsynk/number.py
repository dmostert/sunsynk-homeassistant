"""Number platform for the Sunsynk integration."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from sunsynk.rwsensors import NumberRWSensor

from .coordinator import SunsynkCoordinator
from .entity import SunsynkEntity, rw_icon_for


class SunsynkNumber(SunsynkEntity, NumberEntity):
    """A writable numeric inverter setting."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: SunsynkCoordinator, sensor: NumberRWSensor) -> None:
        """Initialise the number entity."""
        super().__init__(coordinator, sensor)
        self._attr_native_unit_of_measurement = sensor.unit or None
        self._attr_icon = rw_icon_for(sensor)
        self._attr_mode = NumberMode(coordinator.number_mode)
        self._attr_native_step = 0.1 if abs(sensor.factor) < 1 else 1

    @property
    def native_value(self):
        """Return the current value."""
        value = self.sensor_value
        if isinstance(value, bool) or value is None:
            return None
        return value

    @property
    def native_min_value(self) -> float:
        """Return the minimum allowed value."""
        assert isinstance(self.sensor, NumberRWSensor)
        return float(self.coordinator.state.resolve_num(self.sensor.min, 0))

    @property
    def native_max_value(self) -> float:
        """Return the maximum allowed value."""
        assert isinstance(self.sensor, NumberRWSensor)
        return float(self.coordinator.state.resolve_num(self.sensor.max, 100))

    async def async_set_native_value(self, value: float) -> None:
        """Set the inverter setting."""
        assert isinstance(self.sensor, NumberRWSensor)
        await self.coordinator.async_write_sensor(self.sensor, value)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sunsynk numbers from a config entry."""
    coordinator: SunsynkCoordinator = entry.runtime_data.coordinator
    async_add_entities(
        SunsynkNumber(coordinator, sensor)
        for sensor in coordinator.visible_sensors
        if isinstance(sensor, NumberRWSensor)
    )
