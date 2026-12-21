"""Config and options flow for the Sunsynk integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from sunsynk.definitions import ALL_DEFS

from .const import (
    BAUDRATES,
    CONF_ALLOW_GAP,
    CONF_BATCH_SIZE,
    CONF_BAUDRATE,
    CONF_CONNECTION_TYPE,
    CONF_DEVICE,
    CONF_DEVICE_TYPE,
    CONF_DEVICE_TYPE_CODE,
    CONF_DONGLE_SERIAL_NUMBER,
    CONF_EXTRA_SENSORS,
    CONF_HOST,
    CONF_MANUFACTURER,
    CONF_MESSAGE_SPACING,
    CONF_MODBUS_ID,
    CONF_NAME,
    CONF_NUMBER_MODE,
    CONF_PORT,
    CONF_PROG_TIME_INTERVAL,
    CONF_PROTOCOL,
    CONF_READ_ATTEMPTS,
    CONF_SENSOR_DEFINITIONS,
    CONF_SENSOR_GROUPS,
    CONF_SENSOR_OVERRIDES,
    CONF_SERIAL,
    CONF_TIMEOUT,
    CONF_UPDATE_INTERVAL,
    CONNECTION_SERIAL,
    CONNECTION_SOLARMAN,
    CONNECTION_TCP,
    DEFAULT_ALLOW_GAP,
    DEFAULT_BATCH_SIZE,
    DEFAULT_BAUDRATE,
    DEFAULT_MANUFACTURER,
    DEFAULT_MESSAGE_SPACING,
    DEFAULT_MODBUS_ID,
    DEFAULT_NUMBER_MODE,
    DEFAULT_PROG_TIME_INTERVAL,
    DEFAULT_READ_ATTEMPTS,
    DEFAULT_SENSOR_GROUPS,
    DEFAULT_SERIAL_DEVICE,
    DEFAULT_SOLARMAN_PORT,
    DEFAULT_TCP_PORT,
    DEFAULT_TIMEOUT,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
    MAX_ALLOW_GAP,
    MAX_BATCH_SIZE,
    MAX_MESSAGE_SPACING,
    MAX_READ_ATTEMPTS,
    MAX_TIMEOUT,
    MAX_UPDATE_INTERVAL,
    MIN_ALLOW_GAP,
    MIN_BATCH_SIZE,
    MIN_MESSAGE_SPACING,
    MIN_READ_ATTEMPTS,
    MIN_TIMEOUT,
    MIN_UPDATE_INTERVAL,
    NUMBER_MODES,
    PROG_TIME_INTERVALS,
    SENSOR_DEFINITIONS_AUTO,
)
from .inverter import InverterError, async_probe
from .sensor_setup import SENSOR_GROUP_SELECT_OPTIONS

_LOGGER = logging.getLogger(__name__)

_MULTILINE_TEXT = TextSelector(
    TextSelectorConfig(multiline=True, type=TextSelectorType.TEXT)
)


TCP_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_NAME, default=""): cv.string,
        vol.Required(CONF_HOST): cv.string,
        vol.Required(CONF_PORT, default=DEFAULT_TCP_PORT): cv.port,
        vol.Required(CONF_MODBUS_ID, default=DEFAULT_MODBUS_ID): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=247)
        ),
    }
)

SERIAL_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_NAME, default=""): cv.string,
        vol.Required(CONF_DEVICE, default=DEFAULT_SERIAL_DEVICE): cv.string,
        vol.Required(CONF_BAUDRATE, default=DEFAULT_BAUDRATE): vol.In(BAUDRATES),
        vol.Required(CONF_MODBUS_ID, default=DEFAULT_MODBUS_ID): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=247)
        ),
    }
)

SOLARMAN_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_NAME, default=""): cv.string,
        vol.Required(CONF_HOST): cv.string,
        vol.Required(CONF_PORT, default=DEFAULT_SOLARMAN_PORT): cv.port,
        vol.Required(CONF_DONGLE_SERIAL_NUMBER): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=4_294_967_295)
        ),
        vol.Required(CONF_MODBUS_ID, default=DEFAULT_MODBUS_ID): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=247)
        ),
    }
)


class SunsynkConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the Sunsynk config flow."""

    VERSION = 2

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask how the inverter is connected."""
        return self.async_show_menu(
            step_id="user",
            menu_options=[CONNECTION_TCP, CONNECTION_SERIAL, CONNECTION_SOLARMAN],
        )

    async def async_step_tcp(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a Modbus TCP connection."""
        return await self._async_connection_step(CONNECTION_TCP, TCP_SCHEMA, user_input)

    async def async_step_serial(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a serial RS485 connection."""
        return await self._async_connection_step(
            CONNECTION_SERIAL, SERIAL_SCHEMA, user_input
        )

    async def async_step_solarman(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a Solarman Wi-Fi dongle connection."""
        return await self._async_connection_step(
            CONNECTION_SOLARMAN, SOLARMAN_SCHEMA, user_input
        )

    async def _async_connection_step(
        self,
        connection_type: str,
        schema: vol.Schema,
        user_input: dict[str, Any] | None,
    ) -> ConfigFlowResult:
        """Validate a connection form and create the config entry."""
        errors: dict[str, str] = {}

        if user_input is not None:
            data = {**user_input, CONF_CONNECTION_TYPE: connection_type}
            try:
                identity = await async_probe(data)
            except InverterError as err:
                _LOGGER.debug("Unable to connect to inverter: %s", err)
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error probing inverter")
                errors["base"] = "unknown"
            else:
                unique_id = identity.serial or self._fallback_unique_id(
                    connection_type, user_input
                )
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()

                name = str(user_input.get(CONF_NAME, "")).strip()
                title = name or f"Sunsynk {unique_id}"
                data.update(
                    {
                        CONF_SERIAL: identity.serial,
                        CONF_DEVICE_TYPE: identity.device_type,
                        CONF_DEVICE_TYPE_CODE: identity.device_type_code,
                        CONF_PROTOCOL: identity.protocol,
                    }
                )
                return self.async_create_entry(title=title, data=data)

        return self.async_show_form(
            step_id=connection_type,
            data_schema=schema,
            errors=errors,
        )

    @staticmethod
    def _fallback_unique_id(connection_type: str, user_input: dict[str, Any]) -> str:
        """Build a unique id fallback for inverters without a serial number."""
        modbus_id = user_input.get(CONF_MODBUS_ID, DEFAULT_MODBUS_ID)
        if connection_type == CONNECTION_SERIAL:
            return f"serial:{user_input.get(CONF_DEVICE, '')}:{modbus_id}"
        return (
            f"{connection_type}:{user_input.get(CONF_HOST, '')}:"
            f"{user_input.get(CONF_PORT, '')}:{modbus_id}"
        )

    @staticmethod
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow handler."""
        return SunsynkOptionsFlow()


class SunsynkOptionsFlow(OptionsFlow):
    """Handle the Sunsynk options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the integration options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_UPDATE_INTERVAL,
                    default=options.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL),
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=MIN_UPDATE_INTERVAL, max=MAX_UPDATE_INTERVAL),
                ),
                vol.Optional(
                    CONF_SENSOR_GROUPS,
                    default=list(
                        options.get(CONF_SENSOR_GROUPS, DEFAULT_SENSOR_GROUPS)
                    ),
                ): cv.multi_select(SENSOR_GROUP_SELECT_OPTIONS),
                vol.Optional(
                    CONF_EXTRA_SENSORS,
                    default=options.get(CONF_EXTRA_SENSORS, ""),
                ): _MULTILINE_TEXT,
                vol.Optional(
                    CONF_SENSOR_DEFINITIONS,
                    default=options.get(
                        CONF_SENSOR_DEFINITIONS, SENSOR_DEFINITIONS_AUTO
                    ),
                ): vol.In([SENSOR_DEFINITIONS_AUTO, *ALL_DEFS]),
                vol.Optional(
                    CONF_SENSOR_OVERRIDES,
                    default=options.get(CONF_SENSOR_OVERRIDES, ""),
                ): _MULTILINE_TEXT,
                vol.Optional(
                    CONF_TIMEOUT, default=options.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=MIN_TIMEOUT, max=MAX_TIMEOUT),
                ),
                vol.Optional(
                    CONF_READ_ATTEMPTS,
                    default=options.get(CONF_READ_ATTEMPTS, DEFAULT_READ_ATTEMPTS),
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=MIN_READ_ATTEMPTS, max=MAX_READ_ATTEMPTS),
                ),
                vol.Optional(
                    CONF_ALLOW_GAP,
                    default=options.get(CONF_ALLOW_GAP, DEFAULT_ALLOW_GAP),
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=MIN_ALLOW_GAP, max=MAX_ALLOW_GAP),
                ),
                vol.Optional(
                    CONF_BATCH_SIZE,
                    default=options.get(CONF_BATCH_SIZE, DEFAULT_BATCH_SIZE),
                ): vol.All(
                    vol.Coerce(int),
                    vol.Range(min=MIN_BATCH_SIZE, max=MAX_BATCH_SIZE),
                ),
                vol.Optional(
                    CONF_MESSAGE_SPACING,
                    default=options.get(CONF_MESSAGE_SPACING, DEFAULT_MESSAGE_SPACING),
                ): vol.All(
                    vol.Coerce(float),
                    vol.Range(min=MIN_MESSAGE_SPACING, max=MAX_MESSAGE_SPACING),
                ),
                vol.Optional(
                    CONF_PROG_TIME_INTERVAL,
                    default=options.get(
                        CONF_PROG_TIME_INTERVAL, DEFAULT_PROG_TIME_INTERVAL
                    ),
                ): vol.In(PROG_TIME_INTERVALS),
                vol.Optional(
                    CONF_NUMBER_MODE,
                    default=options.get(CONF_NUMBER_MODE, DEFAULT_NUMBER_MODE),
                ): vol.In(NUMBER_MODES),
                vol.Optional(
                    CONF_MANUFACTURER,
                    default=options.get(CONF_MANUFACTURER, DEFAULT_MANUFACTURER),
                ): cv.string,
            }
        )

        return self.async_show_form(step_id="init", data_schema=schema)
