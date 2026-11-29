"""Tests of the polling, whatever the provider behind it."""

from __future__ import annotations

import dataclasses
from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.vpn_monitor.const import CONF_REALTIME_TRAFFIC, CONF_TUNNELS
from custom_components.vpn_monitor.providers import (
    ProviderCapabilities,
    VpnAuthError,
    VpnConnectionError,
)

from .conftest import PEER_PHONE, FakeProvider


async def test_first_poll(hass: HomeAssistant, setup_entry: MockConfigEntry) -> None:
    data = setup_entry.runtime_data.data
    assert data.version == "4.3.0"
    assert set(data.tunnels) == {"wg0", "wg1"}
    assert (data.connected_peers, data.total_peers) == (1, 3)
    assert data.tunnels["wg0"].connected_peers == 1
    assert data.tunnels["wg1"].total_peers == 0


async def test_only_selected_tunnels_are_polled(hass: HomeAssistant, setup_entry: MockConfigEntry) -> None:
    hass.config_entries.async_update_entry(
        setup_entry, options={**setup_entry.options, CONF_TUNNELS: ["wg1"]}
    )
    await hass.async_block_till_done()
    assert set(setup_entry.runtime_data.data.tunnels) == {"wg1"}


async def test_empty_selection_polls_everything(hass: HomeAssistant, setup_entry: MockConfigEntry) -> None:
    hass.config_entries.async_update_entry(setup_entry, options={**setup_entry.options, CONF_TUNNELS: []})
    await hass.async_block_till_done()
    assert set(setup_entry.runtime_data.data.tunnels) == {"wg0", "wg1"}


async def test_realtime_is_asked_for_only_when_supported(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    hass.config_entries.async_update_entry(
        setup_entry, options={**setup_entry.options, CONF_REALTIME_TRAFFIC: True}
    )
    await hass.async_block_till_done()
    assert mock_provider.calls[-1] == ("fetch", (("wg0", "wg1"), True))

    # A provider that cannot measure it is never asked to
    mock_provider.capability_override = dataclasses.replace(
        mock_provider.default_capabilities, realtime_traffic=False
    )
    await setup_entry.runtime_data.async_refresh()
    assert mock_provider.calls[-1] == ("fetch", (("wg0", "wg1"), False))


async def test_connection_error_marks_the_data_stale(
    hass: HomeAssistant,
    setup_entry: MockConfigEntry,
    mock_provider: FakeProvider,
    freezer: FrozenDateTimeFactory,
) -> None:
    mock_provider.error = VpnConnectionError("down")
    freezer.tick(timedelta(seconds=90))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert setup_entry.runtime_data.last_update_success is False


async def test_rejected_credentials_start_a_reauth_flow(
    hass: HomeAssistant,
    setup_entry: MockConfigEntry,
    mock_provider: FakeProvider,
    freezer: FrozenDateTimeFactory,
) -> None:
    mock_provider.error = VpnAuthError("bad key")
    freezer.tick(timedelta(seconds=90))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress_by_handler("vpn_monitor")
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]


async def test_setup_retries_when_the_server_is_down(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    mock_provider.error = VpnConnectionError("boom")
    config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_lookup_helpers_without_data(hass: HomeAssistant, setup_entry: MockConfigEntry) -> None:
    coordinator = setup_entry.runtime_data
    assert coordinator.peer("wg9", PEER_PHONE) is None
    assert coordinator.peer("wg0", "missing") is None
    assert coordinator.tunnel("wg9") is None
    coordinator.data = None
    assert coordinator.peer("wg0", PEER_PHONE) is None
    assert coordinator.tunnel("wg0") is None


async def test_capabilities_default_to_the_class(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    mock_provider.capability_override = None
    assert mock_provider.capabilities is FakeProvider.default_capabilities
    assert isinstance(mock_provider.capabilities, ProviderCapabilities)
