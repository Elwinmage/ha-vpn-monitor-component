"""What every VPN provider reports, in one shape.

Three levels, whatever the technology: a server (one config entry), its tunnels
(a WireGuard interface, an OpenVPN instance) and their peers (a WireGuard peer,
an OpenVPN client).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class PeerData:
    """One peer of one tunnel."""

    id: str
    name: str
    tunnel: str
    connected: bool
    # Blocked on the server side: restricted in WGDashboard, revoked in OpenVPN
    restricted: bool = False
    handshake: datetime | None = None
    # Gibibytes, cumulative
    received: float = 0.0
    sent: float = 0.0
    # Public address the peer is seen from
    endpoint: str | None = None
    # Address the peer holds inside the tunnel
    address: str | None = None
    notes: str | None = None

    @property
    def total(self) -> float:
        """Traffic in both directions."""
        return self.received + self.sent

    @property
    def label(self) -> str:
        """Name of the peer, falling back to a short form of its identifier."""
        return self.name or f"{self.id[:8]}…"


@dataclass(frozen=True)
class TunnelData:
    """One tunnel: a WireGuard interface, an OpenVPN instance."""

    name: str
    enabled: bool
    address: str | None = None
    listen_port: int | None = None
    protocol: str | None = None
    # Gibibytes, cumulative
    received: float = 0.0
    sent: float = 0.0
    # Mebibytes per second, when the provider measures it
    download: float | None = None
    upload: float | None = None
    peers: dict[str, PeerData] = field(default_factory=dict)

    @property
    def connected_peers(self) -> int:
        """Peers currently connected to this tunnel."""
        return sum(1 for peer in self.peers.values() if peer.connected)

    @property
    def total_peers(self) -> int:
        """Peers known to this tunnel, connected or not."""
        return len(self.peers)


@dataclass(frozen=True)
class ServerData:
    """One VPN server, as of the last poll."""

    version: str | None = None
    tunnels: dict[str, TunnelData] = field(default_factory=dict)

    @property
    def connected_peers(self) -> int:
        """Connected peers across every polled tunnel."""
        return sum(tunnel.connected_peers for tunnel in self.tunnels.values())

    @property
    def total_peers(self) -> int:
        """Known peers across every polled tunnel."""
        return sum(tunnel.total_peers for tunnel in self.tunnels.values())
