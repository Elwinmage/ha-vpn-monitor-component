"""Tests of the diagnostics download."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator


async def test_diagnostics_hide_the_secrets(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    setup_entry: MockConfigEntry,
) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    data: dict[str, Any] = await get_diagnostics_for_config_entry(hass, hass_client, setup_entry)

    assert data["entry"]["data"]["api_key"] == "**REDACTED**"
    assert data["entry"]["data"]["url"] == "http://wg.example.test:10086"
    assert data["provider"] == "wgdashboard"
    assert data["capabilities"]["tunnel_switch"] is True
    assert data["server_version"] == "4.3.0"

    peers = data["tunnels"]["wg0"]["peers"]
    assert len(peers) == 3
    # identifiers, names, public endpoints and notes point at people
    assert all(peer["id"] == "**REDACTED**" for peer in peers)
    # redaction only replaces values that are there; the idle peer has no name
    assert {peer["name"] for peer in peers} == {"**REDACTED**", ""}
    assert {peer["endpoint"] for peer in peers} == {"**REDACTED**", None}
    # what stays is what helps debugging
    assert {peer["address"] for peer in peers} == {"10.0.0.2/32", "10.0.0.9/32", None}


async def test_diagnostics_without_a_poll(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    setup_entry: MockConfigEntry,
) -> None:
    assert await async_setup_component(hass, "diagnostics", {})
    setup_entry.runtime_data.data = None
    data: dict[str, Any] = await get_diagnostics_for_config_entry(hass, hass_client, setup_entry)
    assert data["tunnels"] == {}
    assert data["server_version"] is None
