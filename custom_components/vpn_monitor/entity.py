"""Base entities and the three device levels: server, tunnel, peer."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import VpnMonitorCoordinator
from .devices import peer_key, server_key, tunnel_key
from .models import PeerData, TunnelData


class VpnMonitorEntity(CoordinatorEntity[VpnMonitorCoordinator]):
    """Entity attached to the VPN server itself."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: VpnMonitorCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._key = key
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, server_key(entry_id))})

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """Markers the Lovelace card indexes on, independent of the UI language."""
        return {
            "server": self.coordinator.config_entry.entry_id,
            "key": self._key,
            "provider": self.coordinator.provider.key,
        }


class VpnMonitorTunnelEntity(CoordinatorEntity[VpnMonitorCoordinator]):
    """Entity of one tunnel, child device of the server."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: VpnMonitorCoordinator, tunnel: str, key: str) -> None:
        super().__init__(coordinator)
        self._tunnel = tunnel
        self._key = key
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{tunnel}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, tunnel_key(entry_id, tunnel))})

    @property
    def tunnel(self) -> TunnelData | None:
        """Tunnel as of the last poll."""
        return self.coordinator.tunnel(self._tunnel)

    @property
    def available(self) -> bool:
        return super().available and self.tunnel is not None

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """Markers the Lovelace card indexes on, independent of the UI language."""
        return {
            "server": self.coordinator.config_entry.entry_id,
            "key": self._key,
            "provider": self.coordinator.provider.key,
            "tunnel": self._tunnel,
        }


class VpnMonitorPeerEntity(CoordinatorEntity[VpnMonitorCoordinator]):
    """Entity of one peer, child device of its tunnel."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: VpnMonitorCoordinator, peer: PeerData, key: str) -> None:
        super().__init__(coordinator)
        self._tunnel = peer.tunnel
        self._peer_id = peer.id
        self._key = key
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{peer.tunnel}_{peer.id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, peer_key(entry_id, peer.tunnel, peer.id))})

    @property
    def peer(self) -> PeerData | None:
        """Peer as of the last poll, None once it was deleted on the server."""
        return self.coordinator.peer(self._tunnel, self._peer_id)

    @property
    def available(self) -> bool:
        return super().available and self.peer is not None

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """Markers the Lovelace card indexes on, plus the identifier of the peer."""
        return {
            "server": self.coordinator.config_entry.entry_id,
            "key": self._key,
            "provider": self.coordinator.provider.key,
            "tunnel": self._tunnel,
            "peer": self._peer_id,
        }


@callback
def iter_tunnels(coordinator: VpnMonitorCoordinator) -> Iterator[TunnelData]:
    """Tunnels of the last poll, nothing before the first one."""
    data = coordinator.data
    if data is None:
        return
    yield from data.tunnels.values()


@callback
def iter_peers(coordinator: VpnMonitorCoordinator) -> Iterator[PeerData]:
    """Peers of the last poll, across every polled tunnel."""
    for tunnel in iter_tunnels(coordinator):
        yield from tunnel.peers.values()


@callback
def async_add_dynamic_entities(
    coordinator: VpnMonitorCoordinator,
    async_add_entities: AddConfigEntryEntitiesCallback,
    build: Callable[[set[str]], Iterable[Entity]],
) -> None:
    """Add the entities of the current poll, then of every tunnel or peer appearing later."""

    known: set[str] = set()

    @callback
    def _refresh() -> None:
        entities = list(build(known))
        if entities:
            async_add_entities(entities)

    coordinator.config_entry.async_on_unload(coordinator.async_add_listener(_refresh))
    _refresh()
