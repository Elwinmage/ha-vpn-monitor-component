"""Tests of the entities of the three device levels and of their actions."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vpn_monitor.const import DOMAIN
from custom_components.vpn_monitor.providers import ProviderCapabilities, VpnProviderError

from .conftest import PEER_LAPTOP, PEER_OLD, PEER_PHONE, FakeProvider

NEW_PEER = "bmV3UGVlclB1YmxpY0tleQ=="


def entity_id(hass: HomeAssistant, domain: str, unique_id: str) -> str:
    """Resolve an entity by its unique id, so names and languages do not matter."""
    resolved = er.async_get(hass).async_get_entity_id(domain, DOMAIN, unique_id)
    assert resolved is not None, unique_id
    return resolved


def peer_entity(hass: HomeAssistant, entry: MockConfigEntry, domain: str, peer: str, key: str) -> str:
    return entity_id(hass, domain, f"{entry.entry_id}_wg0_{peer}_{key}")


def state_of(hass: HomeAssistant, entity: str) -> Any:
    found = hass.states.get(entity)
    assert found is not None, entity
    return found


async def test_peer_entities(hass: HomeAssistant, setup_entry: MockConfigEntry) -> None:
    connected = peer_entity(hass, setup_entry, "binary_sensor", PEER_PHONE, "connected")
    assert state_of(hass, connected).state == STATE_ON
    assert state_of(hass, connected).attributes["device_class"] == "connectivity"

    received = peer_entity(hass, setup_entry, "sensor", PEER_PHONE, "data_received")
    assert float(state_of(hass, received).state) == 1.25
    assert state_of(hass, received).attributes["unit_of_measurement"] == "GiB"

    assert state_of(hass, peer_entity(hass, setup_entry, "sensor", PEER_PHONE, "endpoint")).state == (
        "198.51.100.7:51820"
    )
    assert state_of(hass, peer_entity(hass, setup_entry, "sensor", PEER_PHONE, "address")).state == (
        "10.0.0.2/32"
    )
    assert state_of(hass, peer_entity(hass, setup_entry, "sensor", PEER_PHONE, "latest_handshake")).state != (
        "unknown"
    )

    laptop = peer_entity(hass, setup_entry, "binary_sensor", PEER_LAPTOP, "connected")
    assert state_of(hass, laptop).state == STATE_OFF
    assert state_of(hass, peer_entity(hass, setup_entry, "sensor", PEER_LAPTOP, "endpoint")).state == (
        "unknown"
    )


async def test_card_attributes_are_on_every_entity(hass: HomeAssistant, setup_entry: MockConfigEntry) -> None:
    peer = state_of(hass, peer_entity(hass, setup_entry, "binary_sensor", PEER_PHONE, "connected"))
    assert peer.attributes["server"] == setup_entry.entry_id
    assert peer.attributes["key"] == "connected"
    assert peer.attributes["tunnel"] == "wg0"
    assert peer.attributes["peer"] == PEER_PHONE
    assert peer.attributes["provider"] == "wgdashboard"

    tunnel = state_of(hass, entity_id(hass, "switch", f"{setup_entry.entry_id}_wg0_tunnel"))
    assert tunnel.attributes["tunnel"] == "wg0"
    assert "peer" not in tunnel.attributes

    server = state_of(hass, entity_id(hass, "sensor", f"{setup_entry.entry_id}_connected_peers"))
    assert server.attributes["key"] == "connected_peers"
    assert "tunnel" not in server.attributes


async def test_tunnel_and_server_entities(hass: HomeAssistant, setup_entry: MockConfigEntry) -> None:
    prefix = f"{setup_entry.entry_id}_wg0"
    assert state_of(hass, entity_id(hass, "sensor", f"{prefix}_connected_peers")).state == "1"
    assert state_of(hass, entity_id(hass, "sensor", f"{prefix}_total_peers")).state == "3"
    assert float(state_of(hass, entity_id(hass, "sensor", f"{prefix}_data_received")).state) == 2.0
    assert state_of(hass, entity_id(hass, "sensor", f"{prefix}_address")).state == "10.0.0.1/24"
    assert state_of(hass, entity_id(hass, "sensor", f"{prefix}_listen_port")).state == "51820"
    assert state_of(hass, entity_id(hass, "switch", f"{prefix}_tunnel")).state == STATE_ON
    assert state_of(hass, entity_id(hass, "switch", f"{setup_entry.entry_id}_wg1_tunnel")).state == STATE_OFF

    server = setup_entry.entry_id
    assert state_of(hass, entity_id(hass, "sensor", f"{server}_connected_peers")).state == "1"
    assert state_of(hass, entity_id(hass, "sensor", f"{server}_total_peers")).state == "3"
    assert state_of(hass, entity_id(hass, "sensor", f"{server}_tunnels")).state == "2"


async def test_blocked_peer_is_off_and_marked(hass: HomeAssistant, setup_entry: MockConfigEntry) -> None:
    assert (
        state_of(hass, peer_entity(hass, setup_entry, "binary_sensor", PEER_OLD, "connected")).state
        == STATE_OFF
    )
    assert state_of(hass, peer_entity(hass, setup_entry, "switch", PEER_OLD, "access")).state == STATE_OFF


async def test_entities_go_unavailable_when_a_peer_is_deleted(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    connected = peer_entity(hass, setup_entry, "binary_sensor", PEER_PHONE, "connected")
    mock_provider.server.tunnels["wg0"].peers.clear()
    await setup_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert state_of(hass, connected).state == STATE_UNAVAILABLE


async def test_a_new_peer_gets_its_entities(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    peers = mock_provider.server.tunnels["wg0"].peers
    peers[NEW_PEER] = dataclasses.replace(peers[PEER_PHONE], id=NEW_PEER, name="tablet")
    await setup_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert (
        state_of(hass, peer_entity(hass, setup_entry, "binary_sensor", NEW_PEER, "connected")).state
        == STATE_ON
    )
    assert state_of(hass, peer_entity(hass, setup_entry, "switch", NEW_PEER, "access")).state == STATE_ON


async def test_tunnel_switch(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    switch = entity_id(hass, "switch", f"{setup_entry.entry_id}_wg0_tunnel")
    await hass.services.async_call("switch", "turn_off", {ATTR_ENTITY_ID: switch}, blocking=True)
    await hass.async_block_till_done()
    assert ("tunnel", ("wg0", False)) in mock_provider.calls
    assert state_of(hass, switch).state == STATE_OFF

    # already in the wanted state: the server is left alone
    mock_provider.calls.clear()
    await hass.services.async_call("switch", "turn_off", {ATTR_ENTITY_ID: switch}, blocking=True)
    assert [call for call in mock_provider.calls if call[0] == "tunnel"] == []

    await hass.services.async_call("switch", "turn_on", {ATTR_ENTITY_ID: switch}, blocking=True)
    await hass.async_block_till_done()
    assert state_of(hass, switch).state == STATE_ON


async def test_optimistic_switch_state_yields_to_the_next_poll(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    switch = entity_id(hass, "switch", f"{setup_entry.entry_id}_wg0_tunnel")
    await hass.services.async_call("switch", "turn_off", {ATTR_ENTITY_ID: switch}, blocking=True)
    assert state_of(hass, switch).state == STATE_OFF

    # the server brought the tunnel back up on its own
    tunnels = mock_provider.server.tunnels
    tunnels["wg0"] = dataclasses.replace(tunnels["wg0"], enabled=True)
    await setup_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert state_of(hass, switch).state == STATE_ON


async def test_peer_access_switch(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    switch = peer_entity(hass, setup_entry, "switch", PEER_PHONE, "access")
    await hass.services.async_call("switch", "turn_off", {ATTR_ENTITY_ID: switch}, blocking=True)
    assert ("access", ("wg0", PEER_PHONE, False)) in mock_provider.calls

    blocked = peer_entity(hass, setup_entry, "switch", PEER_OLD, "access")
    await hass.services.async_call("switch", "turn_on", {ATTR_ENTITY_ID: blocked}, blocking=True)
    assert ("access", ("wg0", PEER_OLD, True)) in mock_provider.calls

    # already allowed: nothing is sent
    mock_provider.calls.clear()
    await hass.services.async_call("switch", "turn_on", {ATTR_ENTITY_ID: switch}, blocking=True)
    assert mock_provider.calls == []


@pytest.mark.parametrize(
    ("domain", "service", "key", "match"),
    [
        ("switch", "turn_off", "access", "phone"),
        ("button", "press", "reset_data", "phone"),
    ],
)
async def test_failures_are_reported(
    hass: HomeAssistant,
    setup_entry: MockConfigEntry,
    mock_provider: FakeProvider,
    domain: str,
    service: str,
    key: str,
    match: str,
) -> None:
    registry = er.async_get(hass)
    entity = peer_entity(hass, setup_entry, domain, PEER_PHONE, key)
    if registry.async_get(entity).disabled_by is not None:
        registry.async_update_entity(entity, disabled_by=None)
        await hass.config_entries.async_reload(setup_entry.entry_id)
        await hass.async_block_till_done()

    mock_provider.error = VpnProviderError("busy")
    with pytest.raises(HomeAssistantError, match=match):
        await hass.services.async_call(domain, service, {ATTR_ENTITY_ID: entity}, blocking=True)


async def test_tunnel_switch_failure_is_reported(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    switch = entity_id(hass, "switch", f"{setup_entry.entry_id}_wg0_tunnel")
    mock_provider.error = VpnProviderError("busy")
    with pytest.raises(HomeAssistantError, match="wg0"):
        await hass.services.async_call("switch", "turn_off", {ATTR_ENTITY_ID: switch}, blocking=True)


async def test_reset_button(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    registry = er.async_get(hass)
    button = peer_entity(hass, setup_entry, "button", PEER_PHONE, "reset_data")
    # the button is opt-in: it briefly reconnects the peer
    assert registry.async_get(button).disabled_by is er.RegistryEntryDisabler.INTEGRATION
    registry.async_update_entity(button, disabled_by=None)
    await hass.config_entries.async_reload(setup_entry.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call("button", "press", {ATTR_ENTITY_ID: button}, blocking=True)
    assert ("reset", ("wg0", PEER_PHONE)) in mock_provider.calls


async def test_refresh_button_polls_immediately(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    button = entity_id(hass, "button", f"{setup_entry.entry_id}_refresh")
    peers = mock_provider.server.tunnels["wg0"].peers
    peers[PEER_PHONE] = dataclasses.replace(peers[PEER_PHONE], connected=False)

    await hass.services.async_call("button", "press", {ATTR_ENTITY_ID: button}, blocking=True)
    await hass.async_block_till_done()

    # not debounced: the new state is there right after the press
    connected = peer_entity(hass, setup_entry, "binary_sensor", PEER_PHONE, "connected")
    assert state_of(hass, connected).state == STATE_OFF


async def test_a_read_only_provider_gets_no_switch_and_no_peer_button(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    mock_provider.capability_override = ProviderCapabilities()
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, config_entry.entry_id)
    assert not [entity for entity in entities if entity.domain == "switch"]
    buttons = [entity for entity in entities if entity.domain == "button"]
    # only the refresh button, which every provider supports
    assert [entity.unique_id for entity in buttons] == [f"{config_entry.entry_id}_refresh"]
    # and the throughput sensors are not created either
    assert not [entity for entity in entities if entity.unique_id.endswith("download_speed")]


async def test_a_provider_that_can_disconnect_gets_the_button(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    mock_provider.capability_override = ProviderCapabilities(peer_disconnect=True)
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    button = peer_entity(hass, config_entry, "button", PEER_PHONE, "disconnect")
    await hass.services.async_call("button", "press", {ATTR_ENTITY_ID: button}, blocking=True)
    assert ("disconnect", ("wg0", PEER_PHONE)) in mock_provider.calls

    # a peer that is not connected cannot be disconnected
    idle = peer_entity(hass, config_entry, "button", PEER_LAPTOP, "disconnect")
    assert state_of(hass, idle).state == STATE_UNAVAILABLE


async def test_disconnect_failure_is_reported(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    mock_provider.capability_override = ProviderCapabilities(peer_disconnect=True)
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    button = peer_entity(hass, config_entry, "button", PEER_PHONE, "disconnect")
    mock_provider.error = VpnProviderError("busy")
    with pytest.raises(HomeAssistantError, match="phone"):
        await hass.services.async_call("button", "press", {ATTR_ENTITY_ID: button}, blocking=True)


async def test_a_provider_that_only_switches_tunnels(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    """Peers get no access switch when the provider cannot block them."""
    mock_provider.capability_override = ProviderCapabilities(tunnel_switch=True)
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    switches = [
        entity.unique_id
        for entity in er.async_entries_for_config_entry(registry, config_entry.entry_id)
        if entity.domain == "switch"
    ]
    assert sorted(switches) == [
        f"{config_entry.entry_id}_wg0_tunnel",
        f"{config_entry.entry_id}_wg1_tunnel",
    ]
