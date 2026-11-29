"""Paths taken when the server no longer has a tunnel or a peer."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vpn_monitor.binary_sensor import VpnMonitorPeerConnectivity
from custom_components.vpn_monitor.button import (
    VpnMonitorPeerDisconnectButton,
    VpnMonitorPeerResetButton,
)
from custom_components.vpn_monitor.devices import async_sync_devices
from custom_components.vpn_monitor.entity import iter_peers, iter_tunnels
from custom_components.vpn_monitor.models import PeerData
from custom_components.vpn_monitor.sensor import (
    PEER_SENSORS,
    SERVER_SENSORS,
    TUNNEL_SENSORS,
    VpnMonitorPeerSensor,
    VpnMonitorServerSensor,
    VpnMonitorTunnelSensor,
)
from custom_components.vpn_monitor.switch import (
    VpnMonitorPeerAccessSwitch,
    VpnMonitorTunnelSwitch,
)

from .conftest import FakeProvider

GONE = PeerData(id="gone", name="gone", tunnel="wg9", connected=False)


async def test_iterators_are_empty_before_the_first_poll(
    hass: HomeAssistant, setup_entry: MockConfigEntry
) -> None:
    coordinator = setup_entry.runtime_data
    coordinator.data = None
    assert list(iter_tunnels(coordinator)) == []
    assert list(iter_peers(coordinator)) == []


async def test_entities_of_a_gone_tunnel_or_peer_have_no_value(
    hass: HomeAssistant, setup_entry: MockConfigEntry
) -> None:
    coordinator = setup_entry.runtime_data

    tunnel = VpnMonitorTunnelSwitch(coordinator, "wg9")
    assert tunnel.available is False
    assert tunnel.is_on is None

    access = VpnMonitorPeerAccessSwitch(coordinator, GONE)
    assert access.available is False
    assert access.is_on is None
    assert VpnMonitorPeerConnectivity(coordinator, GONE).is_on is None

    for description in TUNNEL_SENSORS:
        assert VpnMonitorTunnelSensor(coordinator, "wg9", description).native_value is None
    for description in PEER_SENSORS:
        assert VpnMonitorPeerSensor(coordinator, GONE, description).native_value is None

    # a peer that is gone keeps its markers, so the card can still match it
    assert access.extra_state_attributes["peer"] == "gone"
    assert VpnMonitorPeerResetButton(coordinator, GONE).available is False
    assert VpnMonitorPeerDisconnectButton(coordinator, GONE).available is False


async def test_server_sensors_have_no_value_before_the_first_poll(
    hass: HomeAssistant, setup_entry: MockConfigEntry
) -> None:
    coordinator = setup_entry.runtime_data
    coordinator.data = None
    for description in SERVER_SENSORS:
        assert VpnMonitorServerSensor(coordinator, description).native_value is None


async def test_buttons_of_a_gone_peer_do_nothing(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    coordinator = setup_entry.runtime_data
    mock_provider.calls.clear()
    await VpnMonitorPeerResetButton(coordinator, GONE).async_press()
    await VpnMonitorPeerDisconnectButton(coordinator, GONE).async_press()
    assert mock_provider.calls == []


async def test_device_sync_waits_for_the_first_poll(
    hass: HomeAssistant, setup_entry: MockConfigEntry
) -> None:
    coordinator = setup_entry.runtime_data
    coordinator.data = None
    # nothing is known yet, so no device may be created or removed
    async_sync_devices(hass, setup_entry, coordinator)
