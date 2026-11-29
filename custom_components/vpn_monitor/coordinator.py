"""Polling of one VPN server, whatever the provider behind it."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_REALTIME_TRAFFIC,
    CONF_SCAN_INTERVAL,
    CONF_TUNNELS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .models import ServerData, TunnelData
from .providers import VpnAuthError, VpnProvider, VpnProviderError

_LOGGER = logging.getLogger(__name__)

type VpnMonitorConfigEntry = ConfigEntry[VpnMonitorCoordinator]


class VpnMonitorCoordinator(DataUpdateCoordinator[ServerData]):
    """Poll the server through its provider and expose a stable view of it."""

    # The entry is always there for this integration; narrows the base class type
    config_entry: VpnMonitorConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VpnMonitorConfigEntry,
        provider: VpnProvider,
    ) -> None:
        interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} {provider.target}",
            update_interval=timedelta(seconds=interval),
            config_entry=entry,
        )
        self.provider = provider
        # What the device tree was last built from; see devices.async_sync_devices
        self.devices_fingerprint: tuple[object, ...] | None = None

    @property
    def tunnels(self) -> list[str]:
        """Tunnels the user wants, empty list meaning every tunnel."""
        return list(self.config_entry.options.get(CONF_TUNNELS, []))

    @property
    def realtime(self) -> bool:
        """Whether the instant throughput is polled, when the provider offers it."""
        return bool(
            self.provider.capabilities.realtime_traffic
            and self.config_entry.options.get(CONF_REALTIME_TRAFFIC, False)
        )

    async def _async_update_data(self) -> ServerData:
        """Read the server once."""
        try:
            return await self.provider.async_fetch(self.tunnels, self.realtime)
        except VpnAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except VpnProviderError as err:
            raise UpdateFailed(str(err)) from err

    def peer(self, tunnel: str, peer_id: str):
        """Return one peer of the last poll, None when it is gone."""
        found = self.tunnel(tunnel)
        return found.peers.get(peer_id) if found else None

    def tunnel(self, name: str) -> TunnelData | None:
        """Return one tunnel of the last poll, None when it is gone."""
        return self.data.tunnels.get(name) if self.data else None
