"""Sensor platform for the Sunsynk integration."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from sunsynk import Sensor
from sunsynk.rwsensors import RWSensor
from sunsynk.sensors import BinarySensor, Constant

from .coordinator import SunsynkCoordinator
from .entity import (
    SunsynkEntity,
    device_class_for,
    is_text_sensor,
    state_class_for,
)


class SunsynkSensorEntity(SunsynkEntity, SensorEntity):
    """A read-only Sunsynk sensor."""

    def __init__(self, coordinator: SunsynkCoordinator, sensor: Sensor) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator, sensor)
        self._text = is_text_sensor(sensor)
        if self._text:
            self._attr_native_unit_of_measurement = None
            self._attr_device_class = None
        else:
            self._attr_native_unit_of_measurement = sensor.unit or None
            self._attr_device_class = device_class_for(sensor)
            self._attr_suggested_display_precision = 1
        self._attr_state_class = state_class_for(sensor)

    @property
    def native_value(self):
        """Return the sensor value."""
        value = self.sensor_value
        if value is None:
            return None
        if self._text:
            return str(value)
        if isinstance(value, bool):
            return int(value)
        return value


class SunsynkTimeoutSensor(CoordinatorEntity[SunsynkCoordinator], SensorEntity):
    """Diagnostic counter for RS485/Modbus timeouts."""

    _attr_has_entity_name = True
    _attr_name = "RS485 timeouts"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_icon = "mdi:counter"

    def __init__(self, coordinator: SunsynkCoordinator) -> None:
        """Initialise the timeout sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.serial}_timeouts"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> int:
        """Return the timeout count."""
        return int(getattr(self.coordinator.sunsynk, "timeouts", 0) or 0)

    @property
    def extra_state_attributes(self) -> dict[str, int]:
        """Return connection reset diagnostics."""
        return {"connection_resets": self.coordinator.connection_resets}


def _is_sensor_entity(sensor: Sensor) -> bool:
    """Return True when a visible sensor belongs on the sensor platform."""
    if isinstance(sensor, Constant):
        return False
    return not isinstance(sensor, (BinarySensor, RWSensor))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sunsynk sensors from a config entry."""
    coordinator: SunsynkCoordinator = entry.runtime_data.coordinator
    entities = [
        SunsynkSensorEntity(coordinator, sensor)
        for sensor in coordinator.visible_sensors
        if _is_sensor_entity(sensor)
    ]
    entities.append(SunsynkTimeoutSensor(coordinator))
    async_add_entities(entities)
