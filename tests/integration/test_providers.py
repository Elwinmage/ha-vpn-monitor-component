"""Tests of the provider registry and of the defaults of the base class."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant

from custom_components.vpn_monitor.const import CONF_API_KEY, CONF_URL, CONF_VERIFY_SSL
from custom_components.vpn_monitor.providers import async_get_provider, async_provider_keys
from custom_components.vpn_monitor.providers.openvpn import (
    OpenVpnManagementProvider,
    OpenVpnStatusFileProvider,
)
from custom_components.vpn_monitor.providers.wgdashboard import WGDashboardProvider


def test_every_offered_key_resolves_to_a_provider() -> None:
    keys = async_provider_keys()
    assert keys == ["wgdashboard", "openvpn", "openvpn_status"]
    assert [async_get_provider(key) for key in keys] == [
        WGDashboardProvider,
        OpenVpnManagementProvider,
        OpenVpnStatusFileProvider,
    ]


def test_an_unknown_key_is_refused() -> None:
    with pytest.raises(KeyError):
        async_get_provider("carrier-pigeon")


@pytest.mark.parametrize(
    ("provider", "fields"),
    [
        (WGDashboardProvider, {"url", "api_key", "verify_ssl"}),
        (OpenVpnManagementProvider, {"host", "port", "password"}),
        (OpenVpnStatusFileProvider, {"path"}),
    ],
)
def test_each_provider_asks_for_its_own_fields(provider: type, fields: set[str]) -> None:
    assert {str(marker) for marker in provider.config_schema().schema} == fields


async def test_a_provider_that_reports_every_peer_ignores_seeding(hass: HomeAssistant) -> None:
    provider = WGDashboardProvider(
        hass, {CONF_URL: "http://host:10086", CONF_API_KEY: "k", CONF_VERIFY_SSL: True}
    )
    # WireGuard knows its peers whether they are connected or not
    assert provider.seed_peers([("wg0", "peer", "name")]) is None


async def test_unsupported_actions_are_refused(hass: HomeAssistant) -> None:
    provider = OpenVpnStatusFileProvider(hass, {"path": "/dev/null"})
    with pytest.raises(NotImplementedError):
        await provider.async_set_tunnel("openvpn", True)
    with pytest.raises(NotImplementedError):
        await provider.async_set_peer_access("openvpn", "peer", True)
    with pytest.raises(NotImplementedError):
        await provider.async_reset_peer("openvpn", "peer")
    with pytest.raises(NotImplementedError):
        await provider.async_disconnect_peer("openvpn", "peer")
