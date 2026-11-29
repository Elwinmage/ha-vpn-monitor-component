"""Device tree of the integration: server, then tunnels, then peers.

`via_device_id` needs the id of the parent device, so the devices are registered
here, parents first, before the platforms add any entity to them.
"""

from __future__ import annotations

import logging

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN
from .coordinator import VpnMonitorConfigEntry, VpnMonitorCoordinator
from .models import ServerData

_LOGGER = logging.getLogger(__name__)


def server_key(entry_id: str) -> str:
    """Identifier of the VPN server device."""
    return entry_id


def tunnel_key(entry_id: str, tunnel: str) -> str:
    """Identifier of one tunnel."""
    return f"{entry_id}_{tunnel}"


def peer_key(entry_id: str, tunnel: str, peer_id: str) -> str:
    """Identifier of one peer of one tunnel."""
    return f"{entry_id}_{tunnel}_{peer_id}"


@callback
def async_known_peers(hass: HomeAssistant, entry: VpnMonitorConfigEntry) -> list[tuple[str, str, str]]:
    """Return the peers of previous runs, from the devices they left behind.

    A provider that only reports connected peers uses this to keep the others
    visible after a restart.
    """
    prefix = f"{entry.entry_id}_"
    known: list[tuple[str, str, str]] = []
    for device in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id):
        if device.serial_number is None:
            continue
        for domain, key in device.identifiers:
            if domain != DOMAIN or not key.startswith(prefix):
                continue
            # <entry>_<tunnel>_<peer id>, and a peer id may itself hold underscores
            rest = key[len(prefix) :]
            tunnel, separator, peer_id = rest.partition(f"_{device.serial_number}")
            if separator and not peer_id:
                known.append((tunnel, device.serial_number, device.name or ""))
    return known


def _fingerprint(data: ServerData) -> tuple[object, ...]:
    """Return what the device tree is built from, to skip unchanged polls."""
    return (
        data.version,
        tuple(
            (tunnel.name, tuple(sorted((peer.id, peer.label) for peer in tunnel.peers.values())))
            for tunnel in sorted(data.tunnels.values(), key=lambda tunnel: tunnel.name)
        ),
    )


@callback
def async_sync_devices(
    hass: HomeAssistant,
    entry: VpnMonitorConfigEntry,
    coordinator: VpnMonitorCoordinator,
    purge: bool = False,
) -> None:
    """Register the devices of the last poll.

    With purge, which the setup of the entry asks for, the devices of tunnels and
    peers the server no longer has are unlinked as well. A later poll only adds:
    a server that briefly answers with fewer peers must not cost their history.
    """
    data = coordinator.data
    if data is None:
        return
    fingerprint = _fingerprint(data)
    if fingerprint == coordinator.devices_fingerprint:
        return
    coordinator.devices_fingerprint = fingerprint

    registry = dr.async_get(hass)
    entry_id = entry.entry_id
    manufacturer = coordinator.provider.key
    server = registry.async_get_or_create(
        config_entry_id=entry_id,
        identifiers={(DOMAIN, server_key(entry_id))},
        name=entry.title,
        manufacturer=manufacturer,
        model="VPN server",
        sw_version=data.version,
        configuration_url=coordinator.provider.configuration_url,
    )

    alive = {server_key(entry_id)}
    for tunnel in data.tunnels.values():
        key = tunnel_key(entry_id, tunnel.name)
        alive.add(key)
        registered = registry.async_get_or_create(
            config_entry_id=entry_id,
            identifiers={(DOMAIN, key)},
            name=tunnel.name,
            manufacturer=manufacturer,
            model="Tunnel",
            via_device_id=server.id,
        )
        for peer in tunnel.peers.values():
            peer_identifier = peer_key(entry_id, tunnel.name, peer.id)
            alive.add(peer_identifier)
            registry.async_get_or_create(
                config_entry_id=entry_id,
                identifiers={(DOMAIN, peer_identifier)},
                name=peer.label,
                manufacturer=manufacturer,
                model="Peer",
                serial_number=peer.id,
                via_device_id=registered.id,
            )

    if purge:
        _async_remove_stale(registry, entry, alive)


@callback
def _async_remove_stale(registry: dr.DeviceRegistry, entry: VpnMonitorConfigEntry, alive: set[str]) -> None:
    """Unlink the devices of tunnels and peers the server no longer has."""
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        identifiers = {key for domain, key in device.identifiers if domain == DOMAIN}
        if identifiers and not identifiers & alive:
            _LOGGER.debug("Removing device %s, gone from the server", device.name)
            registry.async_update_device(device.id, remove_config_entry_id=entry.entry_id)
