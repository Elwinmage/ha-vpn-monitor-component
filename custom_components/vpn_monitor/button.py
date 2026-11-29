"""Buttons: poll now, reset a peer, disconnect a peer."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import VpnMonitorConfigEntry, VpnMonitorCoordinator
from .entity import (
    VpnMonitorEntity,
    VpnMonitorPeerEntity,
    async_add_dynamic_entities,
    iter_peers,
)
from .models import PeerData
from .providers import VpnProviderError


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VpnMonitorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the refresh button and the per-peer buttons the provider supports."""
    coordinator = entry.runtime_data
    capabilities = coordinator.provider.capabilities
    async_add_entities([VpnMonitorRefreshButton(coordinator)])
    if not (capabilities.peer_reset or capabilities.peer_disconnect):
        return

    @callback
    def build(known: set[str]) -> list[ButtonEntity]:
        entities: list[ButtonEntity] = []
        for peer in iter_peers(coordinator):
            key = f"{peer.tunnel}/{peer.id}"
            if key in known:
                continue
            known.add(key)
            if capabilities.peer_reset:
                entities.append(VpnMonitorPeerResetButton(coordinator, peer))
            if capabilities.peer_disconnect:
                entities.append(VpnMonitorPeerDisconnectButton(coordinator, peer))
        return entities

    async_add_dynamic_entities(coordinator, async_add_entities, build)


class VpnMonitorRefreshButton(VpnMonitorEntity, ButtonEntity):
    """Poll the server now, without waiting for the next interval."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: VpnMonitorCoordinator) -> None:
        super().__init__(coordinator, "refresh")

    async def async_press(self) -> None:
        # async_refresh, not async_request_refresh: a manual press must not be debounced
        await self.coordinator.async_refresh()


class VpnMonitorPeerResetButton(VpnMonitorPeerEntity, ButtonEntity):
    """Reset received and sent counters of a peer."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: VpnMonitorCoordinator, peer: PeerData) -> None:
        super().__init__(coordinator, peer, "reset_data")

    async def async_press(self) -> None:
        found = self.peer
        if found is None:
            return
        try:
            await self.coordinator.provider.async_reset_peer(self._tunnel, self._peer_id)
        except VpnProviderError as err:
            raise HomeAssistantError(f"Could not reset peer {found.label}: {err}") from err
        await self.coordinator.async_request_refresh()


class VpnMonitorPeerDisconnectButton(VpnMonitorPeerEntity, ButtonEntity):
    """Kick a connected peer off its tunnel; it may connect again right after."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: VpnMonitorCoordinator, peer: PeerData) -> None:
        super().__init__(coordinator, peer, "disconnect")

    @property
    def available(self) -> bool:
        found = self.peer
        return super().available and found is not None and found.connected

    async def async_press(self) -> None:
        found = self.peer
        if found is None:
            return
        try:
            await self.coordinator.provider.async_disconnect_peer(self._tunnel, self._peer_id)
        except VpnProviderError as err:
            raise HomeAssistantError(f"Could not disconnect peer {found.label}: {err}") from err
        await self.coordinator.async_request_refresh()
