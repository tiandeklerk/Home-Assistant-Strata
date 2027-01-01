"""Config flow for Strata."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlsplit

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SSL
from homeassistant.core import callback
from homeassistant.helpers import llm
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    TemplateSelector,
)

from .api import (
    StrataAuthError,
    StrataClient,
    StrataConnectionError,
    StrataError,
    StrataHostNotAllowedError,
    StrataNotFoundError,
)
from .const import (
    CONF_API_KEY,
    CONF_LLM_HASS_API,
    CONF_MAX_TOKENS,
    CONF_MAX_TOOL_ITERATIONS,
    CONF_PROMPT,
    CONF_SCAN_INTERVAL,
    CONF_TEMPERATURE,
    DEFAULT_APP_PORT,
    DEFAULT_MAX_TOKENS,
    DEFAULT_MAX_TOOL_ITERATIONS,
    DEFAULT_PORT,
    DEFAULT_PROMPT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TEMPERATURE,
    DOMAIN,
)


_LOGGER = logging.getLogger(__name__)

# Only the form field of the desktop app's step; stored as host and port.
CONF_ADDRESS = "address"


def _app_connection(user_input: dict[str, Any]) -> dict[str, Any]:
    """Turn the app's "Address for other devices" into connection data."""
    return normalize_connection(
        {
            CONF_HOST: user_input[CONF_ADDRESS],
            CONF_PORT: DEFAULT_APP_PORT,
            CONF_API_KEY: user_input.get(CONF_API_KEY),
            CONF_SSL: False,
        }
    )


def _app_schema(current: dict[str, Any]) -> vol.Schema:
    address = current.get(CONF_ADDRESS)
    if address is None and current.get(CONF_HOST):
        address = f"http://{current[CONF_HOST]}:{current[CONF_PORT]}/v1"
    return vol.Schema(
        {
            vol.Required(
                CONF_ADDRESS, description={"suggested_value": address}
            ): str,
            vol.Optional(
                CONF_API_KEY,
                description={"suggested_value": current.get(CONF_API_KEY)},
            ): str,
        }
    )


def _cli_schema(current: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=current.get(CONF_HOST, "")): str,
            vol.Required(
                CONF_PORT, default=current.get(CONF_PORT, DEFAULT_PORT)
            ): vol.Coerce(int),
            vol.Optional(
                CONF_API_KEY,
                description={"suggested_value": current.get(CONF_API_KEY)},
            ): str,
            vol.Optional(CONF_SSL, default=current.get(CONF_SSL, False)): bool,
        }
    )


def normalize_connection(data: dict[str, Any]) -> dict[str, Any]:
    """Accept what people really type: `http://192.168.1.5:8080/`, `pc.local:8080`, ..."""
    data = dict(data)
    raw = str(data[CONF_HOST]).strip()
    parts = urlsplit(raw if "://" in raw else f"//{raw}")
    data[CONF_HOST] = parts.hostname or raw.strip("/")
    if parts.scheme == "https":
        data[CONF_SSL] = True
    try:
        url_port = parts.port
    except ValueError:
        url_port = None
    if url_port:
        data[CONF_PORT] = url_port
    data[CONF_PORT] = int(data[CONF_PORT])
    if not data.get(CONF_API_KEY):
        data.pop(CONF_API_KEY, None)
    else:
        data[CONF_API_KEY] = data[CONF_API_KEY].strip()
    return data


class StrataConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Strata."""

    VERSION = 1

    async def _validate(self, data: dict[str, Any]) -> tuple[dict[str, str], str | None]:
        client = StrataClient(
            async_get_clientsession(self.hass),
            data[CONF_HOST],
            data[CONF_PORT],
            data.get(CONF_API_KEY) or None,
            data.get(CONF_SSL, False),
        )
        try:
            try:
                health = await client.health()
            except StrataNotFoundError:
                # No /health: the sharing address of the desktop app.
                status = await client.app_status()
                if not status["model"]:
                    return {"base": "no_model"}, None
                return {}, status["model"]
            if not isinstance(health, dict) or health.get("service") != "strata":
                return {"base": "not_strata"}, None
            # /v1/status needs the key when one is configured.
            await client.status()
        except StrataAuthError as err:
            error = "invalid_auth", err
        except StrataHostNotAllowedError as err:
            error = "host_not_allowed", err
        except StrataNotFoundError as err:
            error = "not_strata", err
        except StrataConnectionError as err:
            error = "cannot_connect", err
        except StrataError as err:
            error = "unknown", err
        else:
            return {}, health.get("model")
        _LOGGER.warning("Cannot connect to Strata at %s: %s", client.base_url, error[1])
        return {"base": error[0]}, None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask how Strata is run: each way is set up differently."""
        return self.async_show_menu(step_id="user", menu_options=["app", "cli"])

    async def async_step_app(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        data = None if user_input is None else _app_connection(user_input)
        return await self._async_create("app", _app_schema(user_input or {}), data)

    async def async_step_cli(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        data = None if user_input is None else normalize_connection(user_input)
        return await self._async_create("cli", _cli_schema(user_input or {}), data)

    async def _async_create(
        self, step_id: str, schema: vol.Schema, data: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if data is not None:
            self._async_abort_entries_match(
                {CONF_HOST: data[CONF_HOST], CONF_PORT: data[CONF_PORT]}
            )
            errors, _ = await self._validate(data)
            if not errors:
                return self.async_create_entry(
                    title=f"Strata ({data[CONF_HOST]})", data=data
                )
        return self.async_show_form(
            step_id=step_id, data_schema=schema, errors=errors
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            errors, _ = await self._validate({**entry.data, **user_input})
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, data_updates=user_input
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): str}),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address, port or API key without removing the integration."""
        return self.async_show_menu(
            step_id="reconfigure",
            menu_options=["reconfigure_app", "reconfigure_cli"],
        )

    async def async_step_reconfigure_app(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        data = None if user_input is None else _app_connection(user_input)
        schema = _app_schema(user_input or self._get_reconfigure_entry().data)
        return await self._async_update("reconfigure_app", schema, data)

    async def async_step_reconfigure_cli(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        data = None if user_input is None else normalize_connection(user_input)
        schema = _cli_schema(user_input or self._get_reconfigure_entry().data)
        return await self._async_update("reconfigure_cli", schema, data)

    async def _async_update(
        self, step_id: str, schema: vol.Schema, data: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if data is not None:
            errors, _ = await self._validate(data)
            if not errors:
                entry = self._get_reconfigure_entry()
                # A blank key field removes the key.
                new_data = {k: v for k, v in entry.data.items() if k != CONF_API_KEY}
                new_data.update(data)
                return self.async_update_reload_and_abort(entry, data=new_data)
        return self.async_show_form(
            step_id=step_id, data_schema=schema, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> OptionsFlow:
        return StrataOptionsFlow()


class StrataOptionsFlow(OptionsFlow):
    """Conversation agent and polling options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            if not user_input.get(CONF_LLM_HASS_API):
                user_input.pop(CONF_LLM_HASS_API, None)
            return self.async_create_entry(data=user_input)

        opts = self.config_entry.options
        apis = [
            SelectOptionDict(label=api.name, value=api.id)
            for api in llm.async_get_apis(self.hass)
        ]
        schema: dict[Any, Any] = {
            vol.Optional(
                CONF_PROMPT,
                description={"suggested_value": opts.get(CONF_PROMPT, DEFAULT_PROMPT)},
            ): TemplateSelector(),
            vol.Optional(
                CONF_LLM_HASS_API,
                description={"suggested_value": opts.get(CONF_LLM_HASS_API)},
            ): SelectSelector(SelectSelectorConfig(options=apis, multiple=True)),
            vol.Optional(
                CONF_MAX_TOKENS, default=opts.get(CONF_MAX_TOKENS, DEFAULT_MAX_TOKENS)
            ): NumberSelector(NumberSelectorConfig(min=16, max=32768, step=16)),
            vol.Optional(
                CONF_TEMPERATURE, default=opts.get(CONF_TEMPERATURE, DEFAULT_TEMPERATURE)
            ): NumberSelector(NumberSelectorConfig(min=0, max=2, step=0.05)),
            vol.Optional(
                CONF_MAX_TOOL_ITERATIONS,
                default=opts.get(CONF_MAX_TOOL_ITERATIONS, DEFAULT_MAX_TOOL_ITERATIONS),
            ): NumberSelector(NumberSelectorConfig(min=1, max=20, step=1)),
            vol.Optional(
                CONF_SCAN_INTERVAL,
                default=opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): NumberSelector(NumberSelectorConfig(min=2, max=300, step=1)),
        }
        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema))
