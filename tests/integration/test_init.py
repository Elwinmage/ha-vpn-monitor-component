"""Tests of the setup, the unload, the served card and the device tree."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vpn_monitor import CARD_URL, async_setup
from custom_components.vpn_monitor.const import DOMAIN

from .conftest import PEER_OLD, PEER_PHONE, FakeProvider


def device_by_key(hass: HomeAssistant, entry_id: str, suffix: str = "") -> dr.DeviceEntry | None:
    """Return the device of this entry carrying this identifier.

    Identifiers are no longer unique across config entries, so the lookup goes
    through the devices of the entry instead of through async_get_device.
    """
    identifier = (DOMAIN, f"{entry_id}{suffix}")
    for device in dr.async_entries_for_config_entry(dr.async_get(hass), entry_id):
        if identifier in device.identifiers:
            return device
    return None


async def test_setup_and_unload(hass: HomeAssistant, setup_entry: MockConfigEntry) -> None:
    assert setup_entry.state is ConfigEntryState.LOADED
    assert await hass.config_entries.async_unload(setup_entry.entry_id)
    await hass.async_block_till_done()
    assert setup_entry.state is ConfigEntryState.NOT_LOADED


async def test_devices_are_nested_server_tunnel_peer(
    hass: HomeAssistant, setup_entry: MockConfigEntry
) -> None:
    entry_id = setup_entry.entry_id
    server = device_by_key(hass, entry_id)
    tunnel = device_by_key(hass, entry_id, "_wg0")
    peer = device_by_key(hass, entry_id, f"_wg0_{PEER_PHONE}")
    assert server and tunnel and peer
    assert server.sw_version == "4.3.0"
    assert server.configuration_url == "http://wg.example.test:10086"
    assert tunnel.via_device_id == server.id
    assert peer.via_device_id == tunnel.id
    assert peer.name == "phone"
    assert peer.serial_number == PEER_PHONE


async def test_known_peers_are_handed_back_to_the_provider(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    # The first run had nothing to seed
    assert mock_provider.seeded == []

    await hass.config_entries.async_reload(setup_entry.entry_id)
    await hass.async_block_till_done()

    # The second one finds the peers of the first in the device registry
    assert ("wg0", PEER_PHONE, "phone") in mock_provider.seeded
    assert ("wg0", PEER_OLD, "old-tablet") in mock_provider.seeded
    assert len(mock_provider.seeded) == 3


async def test_stale_devices_are_removed_at_setup(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    config_entry.add_to_hass(hass)
    registry = dr.async_get(hass)
    ghost = registry.async_get_or_create(
        config_entry_id=config_entry.entry_id,
        identifiers={(DOMAIN, f"{config_entry.entry_id}_wg0_deleted-peer")},
        name="deleted peer",
    )
    other = registry.async_get_or_create(
        config_entry_id=config_entry.entry_id,
        identifiers={("other_domain", "untouched")},
        name="not ours",
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert registry.async_get(ghost.id) is None
    # devices of another integration keep their link
    assert registry.async_get(other.id) is not None
    assert device_by_key(hass, config_entry.entry_id, f"_wg0_{PEER_OLD}")


async def test_devices_are_rebuilt_only_when_the_tree_changes(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    coordinator = setup_entry.runtime_data
    fingerprint = coordinator.devices_fingerprint
    assert fingerprint is not None

    registry = dr.async_get(hass)
    peer = device_by_key(hass, setup_entry.entry_id, f"_wg0_{PEER_PHONE}")
    assert peer is not None
    registry.async_remove_device(peer.id)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.devices_fingerprint == fingerprint

    # Renaming a peer on the server does change the tree
    import dataclasses

    tunnel = mock_provider.server.tunnels["wg0"]
    renamed = dataclasses.replace(tunnel.peers[PEER_PHONE], name="mobile")
    tunnel.peers[PEER_PHONE] = renamed
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.devices_fingerprint != fingerprint
    found = device_by_key(hass, setup_entry.entry_id, f"_wg0_{PEER_PHONE}")
    assert found is not None and found.name == "mobile"


async def test_card_is_not_served_without_the_http_component(hass: HomeAssistant) -> None:
    hass.http = None
    assert await async_setup(hass, {})


async def test_card_is_not_served_without_the_frontend(hass: HomeAssistant) -> None:
    hass.http = MagicMock()
    assert "frontend" not in hass.config.components
    assert await async_setup(hass, {})


async def test_missing_card_bundle_only_warns(hass: HomeAssistant, no_card: None) -> None:
    hass.http = MagicMock()
    hass.config.components.add("frontend")
    assert await async_setup(hass, {})
    hass.http.async_register_static_paths.assert_not_called()


async def test_card_is_served_and_cache_busted(hass: HomeAssistant) -> None:
    hass.http = MagicMock()
    hass.http.async_register_static_paths = AsyncMock()
    hass.config.components.add("frontend")
    with (
        patch("custom_components.vpn_monitor.CARD_FILE") as card,
        patch("homeassistant.components.frontend.add_extra_js_url") as add_js,
    ):
        card.is_file.return_value = True
        assert await async_setup(hass, {})

    paths = hass.http.async_register_static_paths.call_args[0][0]
    assert paths[0].url_path == CARD_URL
    assert add_js.call_args[0][1].startswith(f"{CARD_URL}?v=")


async def test_setup_uses_no_deprecated_api(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_provider: FakeProvider,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Guard against the next deprecation: Home Assistant logs them as warnings."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    await config_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert "deprecated" not in caplog.text.lower()


async def test_seeding_ignores_devices_of_other_integrations(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    config_entry.add_to_hass(hass)
    registry = dr.async_get(hass)
    registry.async_get_or_create(
        config_entry_id=config_entry.entry_id,
        identifiers={("other_domain", "someone-else")},
        name="not ours",
        serial_number="serial",
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_provider.seeded == []
