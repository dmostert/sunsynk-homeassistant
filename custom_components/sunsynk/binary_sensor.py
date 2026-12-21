"""Binary sensor platform for the Sunsynk integration."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from sunsynk.sensors import BinarySensor

from .coordinator import SunsynkCoordinator
from .entity import SunsynkEntity


class SunsynkBinarySensor(SunsynkEntity, BinarySensorEntity):
    """A read-only Sunsynk binary sensor."""

    @property
    def is_on(self) -> bool | None:
        """Return the binary sensor state."""
        value = self.sensor_value
        if value is None:
            return None
        if isinstance(value, str):
            return value.upper() in {"ON", "1", "TRUE", "YES"}
        return bool(value)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sunsynk binary sensors from a config entry."""
    coordinator: SunsynkCoordinator = entry.runtime_data.coordinator
    async_add_entities(
        SunsynkBinarySensor(coordinator, sensor)
        for sensor in coordinator.visible_sensors
        if isinstance(sensor, BinarySensor)
    )
