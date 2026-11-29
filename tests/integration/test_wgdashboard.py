"""Tests of the WireGuard provider: its HTTP client and its shaping."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from aiohttp import ClientError
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.vpn_monitor.const import CONF_API_KEY, CONF_URL, CONF_VERIFY_SSL
from custom_components.vpn_monitor.providers import (
    VpnAuthError,
    VpnConnectionError,
    VpnProviderError,
)
from custom_components.vpn_monitor.providers.wgdashboard import (
    API_KEY_HEADER,
    WGDashboardClient,
    WGDashboardProvider,
    normalise_url,
    parse_handshake_age,
    scrub,
)

URL = "http://wg.example.test:10086"
PEER = "aG9uZVB1YmxpY0tleQ=="
OTHER = "b3RoZXJQdWJsaWNLZXk="

CONFIGURATIONS = [
    {
        "Name": "wg0",
        "Status": True,
        "Address": "10.0.0.1/24",
        "ListenPort": 51820,
        "Protocol": "wg",
        "DataUsage": {"Total": 3.5, "Sent": 1.5, "Receive": 2.0},
    },
    {"Name": "wg1", "Status": False, "Address": "10.1.0.1/24", "ListenPort": "auto", "DataUsage": {}},
]
INFO_WG0: dict[str, Any] = {
    "configurationPeers": [
        {
            "id": PEER,
            "name": "phone",
            "status": "running",
            "latest_handshake": "0:00:12",
            "allowed_ip": "10.0.0.2/32",
            "endpoint": "198.51.100.7:51820",
            "total_receive": 1.0,
            "total_sent": 0.5,
            "cumu_receive": 0.25,
            "cumu_sent": 0.25,
            "notes": "mobile",
            "private_key": "leak",
            "preshared_key": "leak",
        },
        {
            "id": OTHER,
            "name": "",
            "status": "stopped",
            "latest_handshake": "No Handshake",
            "allowed_ip": "10.0.0.3/32",
            "endpoint": "N/A",
        },
    ],
    "configurationRestrictedPeers": [
        {"id": "cmVzdHJpY3RlZA==", "name": "old", "latest_handshake": "2 days, 3:04:05"}
    ],
}


def build_client(hass: HomeAssistant, url: str = URL, api_key: str | None = "key") -> WGDashboardClient:
    return WGDashboardClient(async_get_clientsession(hass), url, api_key)


def build_provider(hass: HomeAssistant) -> WGDashboardProvider:
    return WGDashboardProvider(hass, {CONF_URL: URL, CONF_API_KEY: "key", CONF_VERIFY_SSL: True})


def mock_server(aioclient_mock: AiohttpClientMocker, realtime: bool = False) -> None:
    """Answer the calls one poll makes."""
    aioclient_mock.get(f"{URL}/api/getDashboardVersion", json={"status": True, "data": "4.3.0"})
    aioclient_mock.get(f"{URL}/api/getWireguardConfigurations", json={"status": True, "data": CONFIGURATIONS})
    aioclient_mock.get(
        f"{URL}/api/getWireguardConfigurationInfo?configurationName=wg0",
        json={"status": True, "data": INFO_WG0},
    )
    aioclient_mock.get(
        f"{URL}/api/getWireguardConfigurationInfo?configurationName=wg1",
        json={"status": True, "data": {"configurationPeers": [], "configurationRestrictedPeers": []}},
    )
    if realtime:
        aioclient_mock.get(
            f"{URL}/api/getWireguardConfigurationRealtimeTraffic?configurationName=wg0",
            json={"status": True, "data": {"sent": 0.25, "recv": 0.5}},
        )


# --- the client ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("http://host:10086", "http://host:10086"),
        ("http://host:10086/", "http://host:10086"),
        ("host:10086", "http://host:10086"),
        ("https://host/wgd/", "https://host/wgd"),
        ("  http://host  ", "http://host"),
    ],
)
def test_normalise_url(raw: str, expected: str) -> None:
    assert normalise_url(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", "ftp://host", "http://"])
def test_normalise_url_rejects(raw: str) -> None:
    with pytest.raises(ValueError):
        normalise_url(raw)


def test_scrub_removes_keys_at_every_level() -> None:
    payload = {
        "peers": [{"id": "a", "private_key": "x", "preshared_key": "y"}],
        "nested": {"psk": "z", "kept": 1},
        "value": 3,
    }
    assert scrub(payload) == {"peers": [{"id": "a"}], "nested": {"kept": 1}, "value": 3}


async def test_handshake_sends_the_api_key(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{URL}/api/handshake", json={"status": True, "data": None})
    await build_client(hass).async_handshake()
    assert aioclient_mock.mock_calls[0][3][API_KEY_HEADER] == "key"


async def test_request_without_api_key(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{URL}/api/handshake", json={"status": True, "data": None})
    await build_client(hass, api_key=None).async_handshake()
    assert API_KEY_HEADER not in aioclient_mock.mock_calls[0][3]


async def test_url_keeps_the_app_prefix(hass: HomeAssistant) -> None:
    assert build_client(hass, "http://host:10086/wgd/").url == "http://host:10086/wgd"


@pytest.mark.parametrize("status", [401, 403])
async def test_rejected_api_key(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int
) -> None:
    aioclient_mock.get(f"{URL}/api/handshake", status=status)
    with pytest.raises(VpnAuthError):
        await build_client(hass).async_handshake()


@pytest.mark.parametrize("failure", [{"status": 500}, {"exc": ClientError("boom")}, {"exc": TimeoutError}])
async def test_unreachable_dashboard(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, failure: dict[str, Any]
) -> None:
    aioclient_mock.get(f"{URL}/api/handshake", **failure)
    with pytest.raises(VpnConnectionError):
        await build_client(hass).async_handshake()


@pytest.mark.parametrize("payload", [{"text": "not json"}, {"json": [1, 2]}])
async def test_unexpected_payload(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, payload: dict[str, Any]
) -> None:
    aioclient_mock.get(f"{URL}/api/handshake", **payload)
    with pytest.raises(VpnProviderError):
        await build_client(hass).async_handshake()


async def test_status_false(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{URL}/api/handshake", json={"status": False, "message": "nope"})
    with pytest.raises(VpnProviderError, match="nope"):
        await build_client(hass).async_handshake()


async def test_status_false_without_message(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{URL}/api/handshake", json={"status": False})
    with pytest.raises(VpnProviderError, match="unknown error"):
        await build_client(hass).async_handshake()


@pytest.mark.parametrize("message", ["API Key does not exist", "Unauthorized access."])
async def test_status_false_about_the_key_is_an_auth_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, message: str
) -> None:
    aioclient_mock.get(f"{URL}/api/handshake", json={"status": False, "message": message})
    with pytest.raises(VpnAuthError):
        await build_client(hass).async_handshake()


async def test_get_version_swallows_errors(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{URL}/api/getDashboardVersion", status=500)
    assert await build_client(hass).async_get_version() is None


async def test_get_version_empty(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{URL}/api/getDashboardVersion", json={"status": True, "data": None})
    assert await build_client(hass).async_get_version() is None


async def test_configurations_drop_nameless_entries(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(
        f"{URL}/api/getWireguardConfigurations",
        json={"status": True, "data": [{"Name": "wg0"}, {"Name": ""}, "junk", {}]},
    )
    assert await build_client(hass).async_get_configurations() == [{"Name": "wg0"}]


@pytest.mark.parametrize(
    ("endpoint", "call"),
    [
        ("getWireguardConfigurations", "async_get_configurations"),
        ("getWireguardConfigurationInfo?configurationName=wg0", "async_get_configuration_info"),
    ],
)
async def test_wrong_payload_type(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, endpoint: str, call: str
) -> None:
    aioclient_mock.get(f"{URL}/api/{endpoint}", json={"status": True, "data": "nope"})
    client = build_client(hass)
    with pytest.raises(VpnProviderError):
        await (
            getattr(client, call)() if "Info" not in endpoint else client.async_get_configuration_info("wg0")
        )


async def test_realtime_traffic_ignores_non_numbers(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(
        f"{URL}/api/getWireguardConfigurationRealtimeTraffic?configurationName=wg0",
        json={"status": True, "data": {"sent": 0.5, "recv": "bad"}},
    )
    assert await build_client(hass).async_get_realtime_traffic("wg0") == {"sent": 0.5}


async def test_realtime_traffic_wrong_type(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(
        f"{URL}/api/getWireguardConfigurationRealtimeTraffic?configurationName=wg0",
        json={"status": True, "data": None},
    )
    assert await build_client(hass).async_get_realtime_traffic("wg0") == {}


# --- the provider -------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0:00:12", timedelta(seconds=12)),
        ("1:02:03", timedelta(hours=1, minutes=2, seconds=3)),
        ("1 day, 0:00:01", timedelta(days=1, seconds=1)),
        ("2 days, 3:04:05", timedelta(days=2, hours=3, minutes=4, seconds=5)),
        ("0:00:12.345678", timedelta(seconds=12)),
    ],
)
def test_parse_handshake_age(raw: str, expected: timedelta) -> None:
    assert parse_handshake_age(raw) == expected


@pytest.mark.parametrize("raw", [None, "", "  ", "N/A", "No Handshake", "never", "0", "yesterday", 42])
def test_parse_handshake_age_without_value(raw: object) -> None:
    assert parse_handshake_age(raw) is None


async def test_check_returns_the_tunnels(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(f"{URL}/api/handshake", json={"status": True, "data": None})
    aioclient_mock.get(f"{URL}/api/getWireguardConfigurations", json={"status": True, "data": CONFIGURATIONS})
    provider = build_provider(hass)
    assert await provider.async_check() == ["wg0", "wg1"]
    assert provider.target == URL
    assert provider.configuration_url == URL
    assert provider.entry_title == "WireGuard wg.example.test:10086"


async def test_fetch_shapes_tunnels_and_peers(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_server(aioclient_mock)
    data = await build_provider(hass).async_fetch([], realtime=False)

    assert data.version == "4.3.0"
    assert set(data.tunnels) == {"wg0", "wg1"}
    assert data.connected_peers == 1
    assert data.total_peers == 3

    wg0 = data.tunnels["wg0"]
    assert (wg0.enabled, wg0.address, wg0.listen_port) == (True, "10.0.0.1/24", 51820)
    assert (wg0.received, wg0.sent) == (2.0, 1.5)
    # realtime is off: the dashboard sleeps one second for it
    assert wg0.download is None

    phone = wg0.peers[PEER]
    # session and cumulative counters are added together
    assert (phone.received, phone.sent, phone.total) == (1.25, 0.75, 2.0)
    assert phone.connected is True
    assert phone.address == "10.0.0.2/32"
    assert phone.endpoint == "198.51.100.7:51820"
    assert phone.handshake is not None

    other = wg0.peers[OTHER]
    assert other.connected is False
    assert other.handshake is None
    # "N/A" is a placeholder, not a value
    assert other.endpoint is None
    assert other.label == f"{OTHER[:8]}…"

    assert wg0.peers["cmVzdHJpY3RlZA=="].restricted is True
    # "auto" is not a port number
    assert data.tunnels["wg1"].listen_port is None


async def test_fetch_keeps_only_the_wanted_tunnels(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_server(aioclient_mock)
    data = await build_provider(hass).async_fetch(["wg1"], realtime=False)
    assert set(data.tunnels) == {"wg1"}


async def test_fetch_with_realtime_traffic(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    mock_server(aioclient_mock, realtime=True)
    data = await build_provider(hass).async_fetch([], realtime=True)
    assert (data.tunnels["wg0"].download, data.tunnels["wg0"].upload) == (0.5, 0.25)
    # wg1 is down, so its throughput is not requested
    assert data.tunnels["wg1"].download is None


async def test_handshake_timestamp_holds_still_between_polls(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> None:
    mock_server(aioclient_mock)
    provider = build_provider(hass)
    first = (await provider.async_fetch([], False)).tunnels["wg0"].peers[PEER].handshake
    assert first is not None

    # 30 s later the dashboard reports a 30 s older handshake: same moment
    freezer.tick(timedelta(seconds=30))
    aioclient_mock.clear_requests()
    INFO_WG0["configurationPeers"][0]["latest_handshake"] = "0:00:42"
    mock_server(aioclient_mock)
    assert (await provider.async_fetch([], False)).tunnels["wg0"].peers[PEER].handshake == first

    # A fresh handshake moves the timestamp forward
    aioclient_mock.clear_requests()
    INFO_WG0["configurationPeers"][0]["latest_handshake"] = "0:00:01"
    mock_server(aioclient_mock)
    second = (await provider.async_fetch([], False)).tunnels["wg0"].peers[PEER].handshake
    assert second is not None and second > first
    INFO_WG0["configurationPeers"][0]["latest_handshake"] = "0:00:12"


async def test_peers_without_an_identifier_are_skipped(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(f"{URL}/api/getDashboardVersion", json={"status": True, "data": None})
    aioclient_mock.get(
        f"{URL}/api/getWireguardConfigurations", json={"status": True, "data": [CONFIGURATIONS[0]]}
    )
    aioclient_mock.get(
        f"{URL}/api/getWireguardConfigurationInfo?configurationName=wg0",
        json={
            "status": True,
            "data": {
                "configurationPeers": [
                    "junk",
                    {"name": "no key"},
                    {"id": "  "},
                    {"PublicKey": "fallback", "status": "running"},
                ],
                "configurationRestrictedPeers": None,
            },
        },
    )
    provider = build_provider(hass)
    data = await provider.async_fetch([], False)
    assert list(data.tunnels["wg0"].peers) == ["fallback"]
    # the peer that left takes its remembered handshake with it
    assert provider._handshakes == {}


async def test_broken_counters_fall_back_to_zero(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    INFO_WG0["configurationPeers"][0]["total_receive"] = "oops"
    mock_server(aioclient_mock)
    data = await build_provider(hass).async_fetch([], False)
    assert data.tunnels["wg0"].peers[PEER].received == 0.25
    INFO_WG0["configurationPeers"][0]["total_receive"] = 1.0


async def test_actions(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(
        f"{URL}/api/toggleWireguardConfiguration?configurationName=wg0",
        json={"status": True, "data": True},
    )
    for endpoint in ("restrictPeers/wg0", "allowAccessPeers/wg0", "resetPeerData/wg0"):
        aioclient_mock.post(f"{URL}/api/{endpoint}", json={"status": True, "data": None})

    provider = build_provider(hass)
    await provider.async_set_tunnel("wg0", True)
    await provider.async_set_peer_access("wg0", PEER, False)
    await provider.async_set_peer_access("wg0", PEER, True)
    await provider.async_reset_peer("wg0", PEER)

    bodies = [call[2] for call in aioclient_mock.mock_calls if call[2]]
    assert {"peers": [PEER]} in bodies
    assert {"id": PEER, "type": "total"} in bodies


async def test_a_departed_peer_takes_its_handshake_along(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_server(aioclient_mock)
    provider = build_provider(hass)
    await provider.async_fetch([], False)
    assert (("wg0", PEER)) in provider._handshakes

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/getWireguardConfigurations", json={"status": True, "data": []})
    await provider.async_fetch([], False)
    assert provider._handshakes == {}


def test_the_dashboard_schema_asks_for_a_url_and_a_key() -> None:
    assert {str(marker) for marker in WGDashboardProvider.config_schema().schema} == {
        CONF_URL,
        CONF_API_KEY,
        CONF_VERIFY_SSL,
    }
