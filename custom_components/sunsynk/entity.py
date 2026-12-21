"""Base entity and sensor metadata helpers for the Sunsynk integration."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from sunsynk import KWH, Sensor, ValType
from sunsynk.sensors import (
    ProtocolVersionSensor,
    SerialSensor,
    TextSensor,
)

from .coordinator import SunsynkCoordinator

_MEASUREMENT_UNITS = {"W", "kW", "V", "A", "Hz", "°C", "°F", "%", "Ah", "VA", "kVA"}

_RW_ICONS = {
    "W": "mdi:flash",
    "V": "mdi:sine-wave",
    "A": "mdi:current-ac",
    "%": "mdi:battery-lock",
}


def is_text_sensor(sensor: Sensor) -> bool:
    """Return True when a sensor produces text values."""
    return isinstance(sensor, (TextSensor, SerialSensor, ProtocolVersionSensor))


def device_class_for(sensor: Sensor) -> SensorDeviceClass | None:
    """Return the Home Assistant device class for a sensor."""
    unit = sensor.unit
    if unit == "W" or unit == "kW":
        return SensorDeviceClass.POWER
    if unit == "V":
        return SensorDeviceClass.VOLTAGE
    if unit == "A":
        return SensorDeviceClass.CURRENT
    if unit == "Hz":
        return SensorDeviceClass.FREQUENCY
    if unit in {"°C", "°F"}:
        return SensorDeviceClass.TEMPERATURE
    if unit == KWH:
        return SensorDeviceClass.ENERGY
    if unit in {"VA", "kVA"}:
        return SensorDeviceClass.APPARENT_POWER
    if unit == "%" and ("soc" in sensor.id or "soh" in sensor.id):
        return SensorDeviceClass.BATTERY
    return None


def state_class_for(sensor: Sensor) -> SensorStateClass | None:
    """Return the Home Assistant state class for a sensor."""
    if is_text_sensor(sensor):
        return None
    if sensor.unit == KWH:
        if sensor.factor > 0:
            return SensorStateClass.TOTAL_INCREASING
        return SensorStateClass.MEASUREMENT
    if sensor.unit in _MEASUREMENT_UNITS:
        return SensorStateClass.MEASUREMENT
    return None


def rw_icon_for(sensor: Sensor) -> str | None:
    """Return an icon for a read/write control sensor."""
    return _RW_ICONS.get(sensor.unit)


class SunsynkEntity(CoordinatorEntity[SunsynkCoordinator]):
    """Common functionality shared by all Sunsynk entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SunsynkCoordinator, sensor: Sensor) -> None:
        """Initialise the entity."""
        super().__init__(coordinator)
        self.sensor = sensor
        self._attr_unique_id = f"{coordinator.serial}_{sensor.id}"
        self._attr_name = sensor.name
        self._attr_device_info = coordinator.device_info

    @property
    def sensor_value(self) -> ValType:
        """Return the latest decoded value for this entity's sensor."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get(self.sensor)
