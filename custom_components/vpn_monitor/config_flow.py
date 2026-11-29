"""Config and options flow: pick a VPN provider, then describe the server."""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Mapping
from typing import Any

import probatio
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_PROVIDER,
    CONF_REALTIME_TRAFFIC,
    CONF_SCAN_INTERVAL,
    CONF_TUNNELS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .coordinator import VpnMonitorConfigEntry
from .providers import (
    VpnAuthError,
    VpnConnectionError,
    VpnProvider,
    VpnProviderError,
    async_get_provider,
    async_provider_keys,
)

_LOGGER = logging.getLogger(__name__)

PROVIDER_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_PROVIDER): SelectSelector(
            SelectSelectorConfig(
                options=async_provider_keys(),
                mode=SelectSelectorMode.LIST,
                translation_key="provider",
            )
        )
    }
)


async def _async_check(hass: HomeAssistant, data: dict[str, Any]) -> tuple[VpnProvider, list[str]]:
    """Build the provider from the user input and ask the server what it holds."""
    provider = async_get_provider(data[CONF_PROVIDER])(hass, data)
    return provider, await provider.async_check()


def _errors_of(err: Exception) -> dict[str, str]:
    """Map a provider failure onto the error shown under the form.

    The form can only show one of four generic reasons, so the real one is
    logged: it is what tells a refused connection from a silent server.
    """
    _LOGGER.warning("Could not reach the VPN server: %s", err)
    if isinstance(err, ValueError):
        return {"base": "invalid_target"}
    if isinstance(err, VpnAuthError):
        return {"base": "invalid_auth"}
    if isinstance(err, VpnConnectionError):
        return {"base": "cannot_connect"}
    return {"base": "unknown"}


class VpnMonitorConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a VPN server."""

    VERSION = 1

    def __init__(self) -> None:
        self._provider_key: str | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask which kind of VPN server this is."""
        if user_input is not None:
            self._provider_key = user_input[CONF_PROVIDER]
            return await self.async_step_server()
        return self.async_show_form(step_id="user", data_schema=PROVIDER_SCHEMA)

    async def async_step_server(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask how to reach the server, with the fields of the chosen provider."""
        assert self._provider_key is not None
        provider_class = async_get_provider(self._provider_key)
        errors: dict[str, str] = {}

        if user_input is not None:
            data = {**user_input, CONF_PROVIDER: self._provider_key}
            try:
                provider, tunnels = await _async_check(self.hass, data)
            except (ValueError, VpnProviderError) as err:
                errors = _errors_of(err)
            else:
                await self.async_set_unique_id(f"{self._provider_key}:{provider.target}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=provider.entry_title,
                    data=data,
                    options={CONF_TUNNELS: tunnels},
                )

        return self.async_show_form(
            step_id="server",
            data_schema=self.add_suggested_values_to_schema(provider_class.config_schema(), user_input),
            description_placeholders={"provider": provider_class.label},
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start again when the server refuses the stored credentials."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the connection details again, keeping the provider."""
        entry = self._get_reauth_entry()
        provider_class = async_get_provider(entry.data[CONF_PROVIDER])
        errors: dict[str, str] = {}

        if user_input is not None:
            data = {**entry.data, **user_input}
            try:
                await _async_check(self.hass, data)
            except (ValueError, VpnProviderError) as err:
                errors = _errors_of(err)
            else:
                return self.async_update_reload_and_abort(entry, data_updates=user_input)

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(provider_class.config_schema(), dict(entry.data)),
            description_placeholders={"provider": provider_class.label},
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change how an existing server is reached."""
        entry = self._get_reconfigure_entry()
        provider_key = entry.data[CONF_PROVIDER]
        provider_class = async_get_provider(provider_key)
        errors: dict[str, str] = {}

        if user_input is not None:
            data = {**user_input, CONF_PROVIDER: provider_key}
            try:
                provider, _ = await _async_check(self.hass, data)
            except (ValueError, VpnProviderError) as err:
                errors = _errors_of(err)
            else:
                await self.async_set_unique_id(f"{provider_key}:{provider.target}")
                self._abort_if_unique_id_mismatch(reason="wrong_server")
                return self.async_update_reload_and_abort(entry, data_updates=data)

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                provider_class.config_schema(), user_input or dict(entry.data)
            ),
            description_placeholders={"provider": provider_class.label},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(entry: VpnMonitorConfigEntry) -> VpnMonitorOptionsFlow:
        """Options of an existing entry."""
        return VpnMonitorOptionsFlow()


class VpnMonitorOptionsFlow(OptionsFlow):
    """Choose the polled tunnels, the interval and the realtime throughput."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the options the provider actually supports."""
        entry = self.config_entry
        provider_class = async_get_provider(entry.data[CONF_PROVIDER])
        # The loaded provider knows what this very server can do; its class is
        # the fallback while the entry is not set up
        coordinator = getattr(entry, "runtime_data", None)
        capabilities = (
            coordinator.provider.capabilities
            if coordinator is not None
            else provider_class.default_capabilities
        )

        if user_input is not None:
            options = {**entry.options, **user_input}
            options[CONF_SCAN_INTERVAL] = int(options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
            return self.async_create_entry(data=options)

        known = list(entry.options.get(CONF_TUNNELS, []))
        fields: dict[Any, Any] = {}

        if capabilities.many_tunnels:
            available = known
            # An unreachable server leaves the entry with the tunnels it knows
            with contextlib.suppress(ValueError, VpnProviderError):
                _, available = await _async_check(self.hass, dict(entry.data))
            fields[probatio.Required(CONF_TUNNELS, default=known)] = SelectSelector(
                SelectSelectorConfig(
                    options=sorted(set(available) | set(known)),
                    multiple=True,
                    mode=SelectSelectorMode.LIST,
                )
            )

        fields[
            probatio.Required(
                CONF_SCAN_INTERVAL,
                default=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            )
        ] = NumberSelector(
            NumberSelectorConfig(
                min=MIN_SCAN_INTERVAL,
                max=MAX_SCAN_INTERVAL,
                step=5,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement="s",
            )
        )

        if capabilities.realtime_traffic:
            fields[
                probatio.Required(
                    CONF_REALTIME_TRAFFIC,
                    default=entry.options.get(CONF_REALTIME_TRAFFIC, False),
                )
            ] = BooleanSelector()

        return self.async_show_form(step_id="init", data_schema=probatio.Schema(fields))
