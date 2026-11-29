"""VPN providers: one connector per technology, one shape of data.

A provider knows how to reach one kind of VPN server, how to read the state of
its tunnels and peers, and which actions it supports. Everything above this
package works on the models of `models.py` only.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, ClassVar

from homeassistant.core import HomeAssistant

from ..models import ServerData


class VpnProviderError(Exception):
    """Base error of a provider."""


class VpnConnectionError(VpnProviderError):
    """The server could not be reached."""


class VpnAuthError(VpnProviderError):
    """The credentials were refused."""


@dataclass(frozen=True)
class ProviderCapabilities:
    """What a provider can do beyond reading, so platforms create what exists."""

    # The tunnel can be brought up and down
    tunnel_switch: bool = False
    # A peer can be blocked and allowed again
    peer_access: bool = False
    # Traffic counters of a peer can be reset
    peer_reset: bool = False
    # A connected peer can be kicked off, without being blocked
    peer_disconnect: bool = False
    # Instant throughput can be measured
    realtime_traffic: bool = False
    # The server holds several tunnels, so the user picks which ones to poll
    many_tunnels: bool = False


class VpnProvider(ABC):
    """One VPN server, reachable and readable."""

    key: ClassVar[str]
    label: ClassVar[str]
    default_capabilities: ClassVar[ProviderCapabilities]

    def __init__(self, hass: HomeAssistant, data: dict[str, Any]) -> None:
        self.hass = hass
        self.data = data

    @property
    def capabilities(self) -> ProviderCapabilities:
        """What this server can do; a provider may narrow it per configuration."""
        return self.default_capabilities

    def seed_peers(self, peers: list[tuple[str, str, str]]) -> None:
        """Take the peers already known from a previous run (tunnel, id, name).

        A provider that only reports connected peers, like OpenVPN, keeps the
        others visible thanks to this; one that reports every peer, like
        WireGuard, has nothing to do with them.
        """
        return None

    @classmethod
    @abstractmethod
    def config_schema(cls) -> Any:
        """Return the fields the user fills in to reach such a server."""

    @property
    @abstractmethod
    def target(self) -> str:
        """What the server is reached at; identifies the entry and is shown to the user."""

    @property
    def configuration_url(self) -> str | None:
        """Address of a web interface for this server, when there is one."""
        return None

    @property
    def entry_title(self) -> str:
        """Name of the config entry: what it is, and where."""
        display = self.target.split("://", 1)[-1]
        return f"{self.label} {display}"

    @abstractmethod
    async def async_check(self) -> list[str]:
        """Check that the server answers and return the tunnels it holds."""

    @abstractmethod
    async def async_fetch(self, tunnels: list[str], realtime: bool) -> ServerData:
        """Read the state of the wanted tunnels, all of them when the list is empty."""

    async def async_set_tunnel(self, tunnel: str, enabled: bool) -> None:
        """Bring a tunnel up or down."""
        raise NotImplementedError

    async def async_set_peer_access(self, tunnel: str, peer_id: str, allowed: bool) -> None:
        """Block a peer, or allow it again."""
        raise NotImplementedError

    async def async_reset_peer(self, tunnel: str, peer_id: str) -> None:
        """Reset the traffic counters of a peer."""
        raise NotImplementedError

    async def async_disconnect_peer(self, tunnel: str, peer_id: str) -> None:
        """Kick a connected peer off the tunnel."""
        raise NotImplementedError


def async_get_provider(key: str) -> type[VpnProvider]:
    """Return the provider class registered under this key."""
    # Imported here so a provider can import this module without a cycle
    from .openvpn import OpenVpnManagementProvider, OpenVpnStatusFileProvider
    from .wgdashboard import WGDashboardProvider

    providers: dict[str, type[VpnProvider]] = {
        provider.key: provider
        for provider in (WGDashboardProvider, OpenVpnManagementProvider, OpenVpnStatusFileProvider)
    }
    return providers[key]


def async_provider_keys() -> list[str]:
    """Return every provider key, in the order they are offered to the user."""
    from .openvpn import OpenVpnManagementProvider, OpenVpnStatusFileProvider
    from .wgdashboard import WGDashboardProvider

    return [
        WGDashboardProvider.key,
        OpenVpnManagementProvider.key,
        OpenVpnStatusFileProvider.key,
    ]
