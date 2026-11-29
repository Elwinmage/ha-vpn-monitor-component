"""Connectivity of each peer."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import VpnMonitorConfigEntry, VpnMonitorCoordinator
from .entity import VpnMonitorPeerEntity, async_add_dynamic_entities, iter_peers
from .models import PeerData


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VpnMonitorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up one connectivity sensor per peer, including peers added later."""
    coordinator = entry.runtime_data

    @callback
    def build(known: set[str]) -> list[BinarySensorEntity]:
        entities: list[BinarySensorEntity] = []
        for peer in iter_peers(coordinator):
            key = f"{peer.tunnel}/{peer.id}"
            if key in known:
                continue
            known.add(key)
            entities.append(VpnMonitorPeerConnectivity(coordinator, peer))
        return entities

    async_add_dynamic_entities(coordinator, async_add_entities, build)


class VpnMonitorPeerConnectivity(VpnMonitorPeerEntity, BinarySensorEntity):
    """On while the peer is connected to its tunnel."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator: VpnMonitorCoordinator, peer: PeerData) -> None:
        super().__init__(coordinator, peer, "connected")

    @property
    def is_on(self) -> bool | None:
        found = self.peer
        return None if found is None else found.connected
