"""Switches: bring a tunnel up or down, and give a peer access to it."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import VpnMonitorConfigEntry, VpnMonitorCoordinator
from .entity import (
    VpnMonitorPeerEntity,
    VpnMonitorTunnelEntity,
    async_add_dynamic_entities,
    iter_tunnels,
)
from .models import PeerData
from .providers import VpnProviderError


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VpnMonitorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches the provider actually supports."""
    coordinator = entry.runtime_data
    capabilities = coordinator.provider.capabilities
    if not (capabilities.tunnel_switch or capabilities.peer_access):
        return

    @callback
    def build(known: set[str]) -> list[SwitchEntity]:
        entities: list[SwitchEntity] = []
        for tunnel in iter_tunnels(coordinator):
            if capabilities.tunnel_switch and tunnel.name not in known:
                known.add(tunnel.name)
                entities.append(VpnMonitorTunnelSwitch(coordinator, tunnel.name))
            if not capabilities.peer_access:
                continue
            for peer in tunnel.peers.values():
                key = f"{tunnel.name}/{peer.id}"
                if key in known:
                    continue
                known.add(key)
                entities.append(VpnMonitorPeerAccessSwitch(coordinator, peer))
        return entities

    async_add_dynamic_entities(coordinator, async_add_entities, build)


class OptimisticMixin(CoordinatorEntity[VpnMonitorCoordinator], SwitchEntity):
    """Show the requested state right away; the next poll confirms it.

    The coordinator polls every minute and its requested refresh is debounced,
    so without this the switch would snap back for a few seconds.
    """

    _optimistic: bool | None = None

    def _apply(self, state: bool | None) -> None:
        self._optimistic = state
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._optimistic = None
        super()._handle_coordinator_update()


class VpnMonitorTunnelSwitch(OptimisticMixin, VpnMonitorTunnelEntity):
    """Up or down state of the tunnel."""

    _attr_device_class = SwitchDeviceClass.SWITCH

    def __init__(self, coordinator: VpnMonitorCoordinator, tunnel: str) -> None:
        super().__init__(coordinator, tunnel, "tunnel")

    @property
    def is_on(self) -> bool | None:
        if self._optimistic is not None:
            return self._optimistic
        found = self.tunnel
        return None if found is None else found.enabled

    async def _async_set(self, target: bool) -> None:
        found = self.tunnel
        if found is None or found.enabled == target:
            return
        try:
            await self.coordinator.provider.async_set_tunnel(self._tunnel, target)
        except VpnProviderError as err:
            raise HomeAssistantError(f"Could not toggle tunnel {self._tunnel}: {err}") from err
        self._apply(target)
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set(False)


class VpnMonitorPeerAccessSwitch(OptimisticMixin, VpnMonitorPeerEntity):
    """On when the peer is allowed on the tunnel, off when it is blocked."""

    _attr_device_class = SwitchDeviceClass.SWITCH

    def __init__(self, coordinator: VpnMonitorCoordinator, peer: PeerData) -> None:
        super().__init__(coordinator, peer, "access")

    @property
    def is_on(self) -> bool | None:
        if self._optimistic is not None:
            return self._optimistic
        found = self.peer
        return None if found is None else not found.restricted

    async def _async_set(self, allow: bool) -> None:
        found = self.peer
        if found is None or found.restricted is not allow:
            return
        try:
            await self.coordinator.provider.async_set_peer_access(self._tunnel, self._peer_id, allow)
        except VpnProviderError as err:
            action = "allow" if allow else "block"
            raise HomeAssistantError(f"Could not {action} peer {found.label}: {err}") from err
        self._apply(allow)
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set(False)
