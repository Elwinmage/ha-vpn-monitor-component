"""Fixtures for the vpn_monitor integration tests."""

from __future__ import annotations

import copy
import dataclasses
from collections.abc import Generator
from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import probatio
import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.selector import BooleanSelector, TextSelector, TextSelectorConfig, TextSelectorType
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vpn_monitor.const import (
    CONF_API_KEY,
    CONF_PROVIDER,
    CONF_REALTIME_TRAFFIC,
    CONF_SCAN_INTERVAL,
    CONF_TUNNELS,
    CONF_URL,
    CONF_VERIFY_SSL,
    DOMAIN,
)
from custom_components.vpn_monitor.models import PeerData, ServerData, TunnelData
from custom_components.vpn_monitor.providers import ProviderCapabilities, VpnProvider

URL = "http://wg.example.test:10086"
PEER_PHONE = "aG9uZVB1YmxpY0tleQ=="
PEER_LAPTOP = "bGFwdG9wUHVibGljS2V5"
PEER_OLD = "b2xkUHVibGljS2V5Cg=="

ALL_CAPABILITIES = ProviderCapabilities(
    tunnel_switch=True,
    peer_access=True,
    peer_reset=True,
    peer_disconnect=False,
    realtime_traffic=True,
    many_tunnels=True,
)


def sample_server(realtime: bool = False) -> ServerData:
    """Two tunnels, three peers: connected, idle and blocked."""
    now = dt_util.utcnow().replace(microsecond=0)
    peers = {
        PEER_PHONE: PeerData(
            id=PEER_PHONE,
            name="phone",
            tunnel="wg0",
            connected=True,
            handshake=now - timedelta(seconds=12),
            received=1.25,
            sent=0.75,
            endpoint="198.51.100.7:51820",
            address="10.0.0.2/32",
            notes="mobile",
        ),
        PEER_LAPTOP: PeerData(id=PEER_LAPTOP, name="", tunnel="wg0", connected=False),
        PEER_OLD: PeerData(
            id=PEER_OLD,
            name="old-tablet",
            tunnel="wg0",
            connected=False,
            restricted=True,
            address="10.0.0.9/32",
        ),
    }
    return ServerData(
        version="4.3.0",
        tunnels={
            "wg0": TunnelData(
                name="wg0",
                enabled=True,
                address="10.0.0.1/24",
                listen_port=51820,
                protocol="wg",
                received=2.0,
                sent=1.5,
                download=0.5 if realtime else None,
                upload=0.25 if realtime else None,
                peers=peers,
            ),
            "wg1": TunnelData(name="wg1", enabled=False, address="10.1.0.1/24"),
        },
    )


class FakeProvider(VpnProvider):
    """A provider that answers from memory and records what it was asked to do."""

    key = "wgdashboard"
    label = "Fake"
    default_capabilities = ALL_CAPABILITIES

    def __init__(self, hass: HomeAssistant, data: dict[str, Any]) -> None:
        super().__init__(hass, data)
        self.server = sample_server()
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self.error: Exception | None = None
        self.seeded: list[tuple[str, str, str]] = []
        self.capability_override: ProviderCapabilities | None = None

    @classmethod
    def config_schema(cls) -> probatio.Schema:
        return probatio.Schema(
            {
                probatio.Required(CONF_URL, default=URL): TextSelector(),
                probatio.Required(CONF_API_KEY): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
                probatio.Required(CONF_VERIFY_SSL, default=True): BooleanSelector(),
            }
        )

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self.capability_override or self.default_capabilities

    @property
    def target(self) -> str:
        return self.data.get(CONF_URL, URL)

    @property
    def configuration_url(self) -> str | None:
        return self.target

    def seed_peers(self, peers: list[tuple[str, str, str]]) -> None:
        self.seeded = list(peers)

    async def async_check(self) -> list[str]:
        self._raise()
        return list(self.server.tunnels)

    async def async_fetch(self, tunnels: list[str], realtime: bool) -> ServerData:
        self._raise()
        self.calls.append(("fetch", (tuple(tunnels), realtime)))
        server = copy.deepcopy(self.server)
        if tunnels:
            server = ServerData(
                version=server.version,
                tunnels={name: t for name, t in server.tunnels.items() if name in tunnels},
            )
        return server

    async def async_set_tunnel(self, tunnel: str, enabled: bool) -> None:
        self.calls.append(("tunnel", (tunnel, enabled)))
        self._raise()
        current = self.server.tunnels[tunnel]
        self.server.tunnels[tunnel] = dataclasses.replace(current, enabled=enabled)

    async def async_set_peer_access(self, tunnel: str, peer_id: str, allowed: bool) -> None:
        self.calls.append(("access", (tunnel, peer_id, allowed)))
        self._raise()

    async def async_reset_peer(self, tunnel: str, peer_id: str) -> None:
        self.calls.append(("reset", (tunnel, peer_id)))
        self._raise()

    async def async_disconnect_peer(self, tunnel: str, peer_id: str) -> None:
        self.calls.append(("disconnect", (tunnel, peer_id)))
        self._raise()

    def _raise(self) -> None:
        if self.error is not None:
            raise self.error


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from custom_components."""


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A configured server with both tunnels polled."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="WireGuard wg.example.test:10086",
        unique_id=f"wgdashboard:{URL}",
        data={
            CONF_PROVIDER: "wgdashboard",
            CONF_URL: URL,
            CONF_API_KEY: "key",
            CONF_VERIFY_SSL: True,
        },
        options={
            CONF_TUNNELS: ["wg0", "wg1"],
            CONF_SCAN_INTERVAL: 60,
            CONF_REALTIME_TRAFFIC: False,
        },
    )


@pytest.fixture
def provider(hass: HomeAssistant, config_entry: MockConfigEntry) -> FakeProvider:
    """The provider instance the integration and the flows will use."""
    return FakeProvider(hass, dict(config_entry.data))


@pytest.fixture
def mock_provider(provider: FakeProvider) -> Generator[FakeProvider]:
    """Hand the fake provider to the integration and to the flows."""

    class BoundFakeProvider(FakeProvider):
        """Always hands back the single instance the test holds."""

        def __new__(cls, hass: HomeAssistant, data: dict[str, Any]) -> FakeProvider:  # type: ignore[misc]
            return provider

    def factory(key: str) -> type[VpnProvider]:
        return BoundFakeProvider

    with (
        patch("custom_components.vpn_monitor.async_get_provider", side_effect=factory),
        patch("custom_components.vpn_monitor.config_flow.async_get_provider", side_effect=factory),
    ):
        yield provider


@pytest.fixture
async def setup_entry(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_provider: FakeProvider
) -> MockConfigEntry:
    """Add the entry and wait for its platforms."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


@pytest.fixture
def no_card() -> Generator[None]:
    """Pretend the card bundle is absent: tests must not depend on a built card."""
    with patch("custom_components.vpn_monitor.CARD_FILE") as card:
        card.is_file.return_value = False
        yield


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Skip the real setup when only the flow matters."""
    with patch("custom_components.vpn_monitor.async_setup_entry", return_value=True) as mock:
        yield mock
