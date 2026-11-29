"""Sensors of the server, of each tunnel and of each peer."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfDataRate, UnitOfInformation
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import VpnMonitorConfigEntry, VpnMonitorCoordinator
from .entity import (
    VpnMonitorEntity,
    VpnMonitorPeerEntity,
    VpnMonitorTunnelEntity,
    async_add_dynamic_entities,
    iter_tunnels,
)
from .models import PeerData, ServerData, TunnelData

type StateValue = str | int | float | datetime | None


@dataclass(frozen=True, kw_only=True)
class ServerSensorDescription(SensorEntityDescription):
    """Sensor computed from the whole server."""

    value_fn: Callable[[ServerData], StateValue]


@dataclass(frozen=True, kw_only=True)
class TunnelSensorDescription(SensorEntityDescription):
    """Sensor computed from one tunnel."""

    value_fn: Callable[[TunnelData], StateValue]
    # Only created when the provider measures the instant throughput
    needs_realtime: bool = False


@dataclass(frozen=True, kw_only=True)
class PeerSensorDescription(SensorEntityDescription):
    """Sensor computed from one peer."""

    value_fn: Callable[[PeerData], StateValue]


SERVER_SENSORS: tuple[ServerSensorDescription, ...] = (
    ServerSensorDescription(
        key="connected_peers",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.connected_peers,
    ),
    ServerSensorDescription(
        key="total_peers",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.total_peers,
    ),
    ServerSensorDescription(
        key="tunnels",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: len(data.tunnels),
    ),
)

TUNNEL_SENSORS: tuple[TunnelSensorDescription, ...] = (
    TunnelSensorDescription(
        key="connected_peers",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda tunnel: tunnel.connected_peers,
    ),
    TunnelSensorDescription(
        key="total_peers",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda tunnel: tunnel.total_peers,
    ),
    TunnelSensorDescription(
        key="data_received",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.GIBIBYTES,
        suggested_display_precision=2,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda tunnel: tunnel.received,
    ),
    TunnelSensorDescription(
        key="data_sent",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.GIBIBYTES,
        suggested_display_precision=2,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda tunnel: tunnel.sent,
    ),
    TunnelSensorDescription(
        key="download_speed",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.MEBIBYTES_PER_SECOND,
        suggested_display_precision=3,
        state_class=SensorStateClass.MEASUREMENT,
        needs_realtime=True,
        value_fn=lambda tunnel: tunnel.download,
    ),
    TunnelSensorDescription(
        key="upload_speed",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.MEBIBYTES_PER_SECOND,
        suggested_display_precision=3,
        state_class=SensorStateClass.MEASUREMENT,
        needs_realtime=True,
        value_fn=lambda tunnel: tunnel.upload,
    ),
    TunnelSensorDescription(
        key="address",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda tunnel: tunnel.address,
    ),
    TunnelSensorDescription(
        key="listen_port",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda tunnel: tunnel.listen_port,
    ),
)

PEER_SENSORS: tuple[PeerSensorDescription, ...] = (
    PeerSensorDescription(
        key="latest_handshake",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda peer: peer.handshake,
    ),
    PeerSensorDescription(
        key="data_received",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.GIBIBYTES,
        suggested_display_precision=2,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda peer: peer.received,
    ),
    PeerSensorDescription(
        key="data_sent",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.GIBIBYTES,
        suggested_display_precision=2,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda peer: peer.sent,
    ),
    PeerSensorDescription(
        key="endpoint",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda peer: peer.endpoint,
    ),
    PeerSensorDescription(
        key="address",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda peer: peer.address,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VpnMonitorConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors, including those of tunnels and peers added later."""
    coordinator = entry.runtime_data
    realtime = coordinator.provider.capabilities.realtime_traffic
    async_add_entities(VpnMonitorServerSensor(coordinator, desc) for desc in SERVER_SENSORS)

    @callback
    def build(known: set[str]) -> list[SensorEntity]:
        entities: list[SensorEntity] = []
        for tunnel in iter_tunnels(coordinator):
            if tunnel.name not in known:
                known.add(tunnel.name)
                entities += [
                    VpnMonitorTunnelSensor(coordinator, tunnel.name, desc)
                    for desc in TUNNEL_SENSORS
                    if realtime or not desc.needs_realtime
                ]
            for peer in tunnel.peers.values():
                key = f"{tunnel.name}/{peer.id}"
                if key in known:
                    continue
                known.add(key)
                entities += [VpnMonitorPeerSensor(coordinator, peer, desc) for desc in PEER_SENSORS]
        return entities

    async_add_dynamic_entities(coordinator, async_add_entities, build)


class VpnMonitorServerSensor(VpnMonitorEntity, SensorEntity):
    """Sensor of the VPN server itself."""

    entity_description: ServerSensorDescription

    def __init__(self, coordinator: VpnMonitorCoordinator, description: ServerSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> StateValue:
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)


class VpnMonitorTunnelSensor(VpnMonitorTunnelEntity, SensorEntity):
    """Sensor of one tunnel."""

    entity_description: TunnelSensorDescription

    def __init__(
        self,
        coordinator: VpnMonitorCoordinator,
        tunnel: str,
        description: TunnelSensorDescription,
    ) -> None:
        super().__init__(coordinator, tunnel, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> StateValue:
        found = self.tunnel
        return None if found is None else self.entity_description.value_fn(found)


class VpnMonitorPeerSensor(VpnMonitorPeerEntity, SensorEntity):
    """Sensor of one peer."""

    entity_description: PeerSensorDescription

    def __init__(
        self,
        coordinator: VpnMonitorCoordinator,
        peer: PeerData,
        description: PeerSensorDescription,
    ) -> None:
        super().__init__(coordinator, peer, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> StateValue:
        found = self.peer
        return None if found is None else self.entity_description.value_fn(found)
