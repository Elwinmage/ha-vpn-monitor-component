"""The VPN Monitor integration: WireGuard and OpenVPN peers in Home Assistant."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import CONF_PROVIDER, DOMAIN
from .coordinator import VpnMonitorConfigEntry, VpnMonitorCoordinator
from .devices import async_known_peers, async_sync_devices
from .providers import async_get_provider

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SENSOR,
    Platform.SWITCH,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

CARD_FILE = Path(__file__).parent / "frontend" / "vpn-monitor-card.js"
CARD_URL = f"/{DOMAIN}/frontend/vpn-monitor-card.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the Lovelace card and load it in every frontend session."""
    if hass.http is None or "frontend" not in hass.config.components:
        return True
    if not await hass.async_add_executor_job(CARD_FILE.is_file):
        _LOGGER.warning(
            "Card not found in %s (run 'npm run build' in card/ for a development checkout)",
            CARD_FILE,
        )
        return True
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    version = (await async_get_integration(hass, DOMAIN)).version
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(CARD_FILE), True)])
    # The version busts the browser cache after each update of the integration
    add_extra_js_url(hass, f"{CARD_URL}?v={version}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: VpnMonitorConfigEntry) -> bool:
    """Set up one VPN server from a config entry."""
    provider = async_get_provider(entry.data[CONF_PROVIDER])(hass, dict(entry.data))
    # Peers of earlier runs, so a provider that only reports connected ones
    # keeps the others visible
    provider.seed_peers(async_known_peers(hass, entry))

    coordinator = VpnMonitorCoordinator(hass, entry, provider)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    @callback
    def _sync_devices() -> None:
        async_sync_devices(hass, entry, coordinator)

    # Devices first, and on every later poll: an entity can only join a device
    # that exists, and a child needs the id of its parent. The purge happens
    # once, here: later polls only add devices
    async_sync_devices(hass, entry, coordinator, purge=True)
    entry.async_on_unload(coordinator.async_add_listener(_sync_devices))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: VpnMonitorConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_options_updated(hass: HomeAssistant, entry: VpnMonitorConfigEntry) -> None:
    """Tunnels, interval and realtime option all change what is polled."""
    await hass.config_entries.async_reload(entry.entry_id)
