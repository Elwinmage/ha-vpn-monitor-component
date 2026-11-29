"""Diagnostics for the VPN Monitor integration."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_API_KEY, CONF_PASSWORD
from .coordinator import VpnMonitorConfigEntry

# Peer identifiers and public endpoints point at people and their sites
REDACT_CONFIG = {CONF_API_KEY, CONF_PASSWORD}
REDACT_PEER = {"id", "name", "endpoint", "notes"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: VpnMonitorConfigEntry
) -> dict[str, Any]:
    """Return the entry and the last poll, without secrets."""
    coordinator = entry.runtime_data
    data = coordinator.data
    tunnels: dict[str, Any] = {}
    if data is not None:
        for name, tunnel in data.tunnels.items():
            payload = asdict(tunnel)
            payload["peers"] = [async_redact_data(peer, REDACT_PEER) for peer in payload["peers"].values()]
            tunnels[name] = payload

    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), REDACT_CONFIG),
            "options": dict(entry.options),
        },
        "provider": coordinator.provider.key,
        "capabilities": asdict(coordinator.provider.capabilities),
        "server_version": data.version if data else None,
        "tunnels": tunnels,
    }
