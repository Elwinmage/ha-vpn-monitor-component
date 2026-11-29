"""WireGuard, through the REST API of WGDashboard."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import Any, ClassVar
from urllib.parse import urlsplit, urlunsplit

import probatio
from aiohttp import ClientError, ClientSession, ClientTimeout
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util import dt as dt_util

from ..const import (
    CONF_API_KEY,
    CONF_URL,
    CONF_VERIFY_SSL,
    DEFAULT_TIMEOUT,
    HANDSHAKE_STABLE_WINDOW,
)
from ..models import PeerData, ServerData, TunnelData
from . import (
    ProviderCapabilities,
    VpnAuthError,
    VpnConnectionError,
    VpnProvider,
    VpnProviderError,
)

_LOGGER = logging.getLogger(__name__)

DEFAULT_PORT = 10086
API_KEY_HEADER = "wg-dashboard-apikey"

# WGDashboard returns the whole peer row, which carries the WireGuard private key and
# the preshared key of the peer. They are dropped on arrival: they must never reach
# the states, the debug logs or the diagnostics of Home Assistant.
SECRET_FIELDS = frozenset({"private_key", "preshared_key", "PrivateKey", "PresharedKey", "psk"})

# "0:01:23", "1 day, 2:03:04": what WGDashboard stores as the age of the last
# handshake, built from str(timedelta)
_AGE_PATTERN = re.compile(
    r"^(?:(?P<days>\d+)\s+days?,\s*)?(?P<hours>\d+):(?P<minutes>\d{1,2}):(?P<seconds>\d{1,2})"
)
_NO_HANDSHAKE = {"", "n/a", "no handshake", "none", "never", "0"}


def scrub(payload: Any) -> Any:
    """Return payload without any secret field, recursively."""
    if isinstance(payload, dict):
        return {k: scrub(v) for k, v in payload.items() if k not in SECRET_FIELDS}
    if isinstance(payload, list):
        return [scrub(item) for item in payload]
    return payload


def normalise_url(url: str) -> str:
    """Return the dashboard base URL without a trailing slash, scheme included."""
    candidate = url.strip()
    if not candidate:
        raise ValueError("empty url")
    if "://" not in candidate:
        candidate = f"http://{candidate}"
    parts = urlsplit(candidate)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError(f"unsupported url: {url}")
    # An app_prefix is part of the path and has to be kept (http://host:10086/wgd)
    return urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), "", ""))


def parse_handshake_age(value: Any) -> timedelta | None:
    """Return the age of the last handshake, None when the peer never completed one."""
    if value is None:
        return None
    text = str(value).strip()
    if text.lower() in _NO_HANDSHAKE:
        return None
    match = _AGE_PATTERN.match(text)
    if match is None:
        return None
    parts = match.groupdict()
    return timedelta(
        days=int(parts["days"] or 0),
        hours=int(parts["hours"]),
        minutes=int(parts["minutes"]),
        seconds=int(parts["seconds"]),
    )


def _as_float(value: Any) -> float:
    """Return a float for a numeric payload field, 0.0 for anything else."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _as_text(value: Any) -> str | None:
    """Return a printable value, None for the placeholders of the dashboard."""
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.upper() == "N/A":
        return None
    return text


class WGDashboardClient:
    """Minimal client for the endpoints the integration needs."""

    def __init__(
        self,
        session: ClientSession,
        url: str,
        api_key: str | None = None,
        verify_ssl: bool = True,
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        self._session = session
        self._url = normalise_url(url)
        self._api_key = api_key
        self._verify_ssl = verify_ssl
        self._timeout = ClientTimeout(total=timeout)

    @property
    def url(self) -> str:
        """Base URL of the dashboard."""
        return self._url

    async def _request(self, method: str, endpoint: str, json: dict[str, Any] | None = None) -> Any:
        """Call one endpoint and return the scrubbed `data` of the response envelope."""
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers[API_KEY_HEADER] = self._api_key
        target = f"{self._url}/api/{endpoint}"
        try:
            response = await self._session.request(
                method,
                target,
                json=json,
                headers=headers,
                ssl=self._verify_ssl,
                timeout=self._timeout,
            )
            if response.status in (401, 403):
                raise VpnAuthError("the dashboard refused the API key")
            response.raise_for_status()
            payload = await response.json(content_type=None)
        except VpnProviderError:
            raise
        except (ClientError, TimeoutError) as err:
            raise VpnConnectionError(f"{target}: {err}") from err
        except ValueError as err:
            raise VpnProviderError(f"{target}: invalid JSON response") from err

        if not isinstance(payload, dict):
            raise VpnProviderError(f"{target}: unexpected response")
        if payload.get("status") is False:
            message = payload.get("message") or "unknown error"
            if "unauthorized" in str(message).lower() or "api key" in str(message).lower():
                raise VpnAuthError(str(message))
            raise VpnProviderError(str(message))
        return scrub(payload.get("data"))

    async def async_handshake(self) -> None:
        """Check that the dashboard answers and accepts the API key."""
        await self._request("GET", "handshake")

    async def async_get_version(self) -> str | None:
        """Return the dashboard version, which needs no authentication."""
        try:
            version = await self._request("GET", "getDashboardVersion")
        except VpnProviderError:
            return None
        return str(version) if version else None

    async def async_get_configurations(self) -> list[dict[str, Any]]:
        """Return every WireGuard configuration known to the dashboard."""
        data = await self._request("GET", "getWireguardConfigurations")
        if not isinstance(data, list):
            raise VpnProviderError("getWireguardConfigurations did not return a list")
        return [item for item in data if isinstance(item, dict) and item.get("Name")]

    async def async_get_configuration_info(self, name: str) -> dict[str, Any]:
        """Return info, peers and restricted peers of one configuration."""
        data = await self._request("GET", f"getWireguardConfigurationInfo?configurationName={name}")
        if not isinstance(data, dict):
            raise VpnProviderError(f"getWireguardConfigurationInfo({name}) failed")
        return data

    async def async_get_realtime_traffic(self, name: str) -> dict[str, float]:
        """Return the instant throughput in MiB/s. The dashboard sleeps one second."""
        data = await self._request(
            "GET", f"getWireguardConfigurationRealtimeTraffic?configurationName={name}"
        )
        if not isinstance(data, dict):
            return {}
        return {key: float(data[key]) for key in ("sent", "recv") if isinstance(data.get(key), (int, float))}

    async def async_toggle_configuration(self, name: str) -> bool:
        """Bring the interface up or down and return its new state."""
        data = await self._request("GET", f"toggleWireguardConfiguration?configurationName={name}")
        return bool(data)

    async def async_restrict_peers(self, name: str, peers: list[str]) -> None:
        """Remove the peers from the running interface, keeping them in the database."""
        await self._request("POST", f"restrictPeers/{name}", json={"peers": peers})

    async def async_allow_peers(self, name: str, peers: list[str]) -> None:
        """Give the restricted peers access to the interface again."""
        await self._request("POST", f"allowAccessPeers/{name}", json={"peers": peers})

    async def async_reset_peer_data(self, name: str, peer_id: str, mode: str = "total") -> None:
        """Reset the traffic counters of one peer. The dashboard reconnects the peer."""
        await self._request("POST", f"resetPeerData/{name}", json={"id": peer_id, "type": mode})


class WGDashboardProvider(VpnProvider):
    """WireGuard interfaces and peers, read through WGDashboard."""

    key: ClassVar[str] = "wgdashboard"
    label: ClassVar[str] = "WireGuard"
    default_capabilities: ClassVar[ProviderCapabilities] = ProviderCapabilities(
        tunnel_switch=True,
        peer_access=True,
        peer_reset=True,
        realtime_traffic=True,
        many_tunnels=True,
    )

    def __init__(self, hass: HomeAssistant, data: dict[str, Any]) -> None:
        super().__init__(hass, data)
        verify_ssl = data.get(CONF_VERIFY_SSL, True)
        self.client = WGDashboardClient(
            async_get_clientsession(hass, verify_ssl),
            data[CONF_URL],
            data.get(CONF_API_KEY),
            verify_ssl,
        )
        self._version: str | None = None
        # Last handshake per peer, so a few seconds of drift are not recorded
        self._handshakes: dict[tuple[str, str], datetime] = {}

    @classmethod
    def config_schema(cls) -> probatio.Schema:
        """Fields the user fills in to reach a dashboard."""
        return probatio.Schema(
            {
                probatio.Required(CONF_URL, default=f"http://homeassistant.local:{DEFAULT_PORT}"): (
                    TextSelector(TextSelectorConfig(type=TextSelectorType.URL))
                ),
                probatio.Required(CONF_API_KEY): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
                probatio.Required(CONF_VERIFY_SSL, default=True): BooleanSelector(),
            }
        )

    @property
    def target(self) -> str:
        return self.client.url

    @property
    def configuration_url(self) -> str | None:
        return self.client.url

    async def async_check(self) -> list[str]:
        await self.client.async_handshake()
        return [str(conf["Name"]) for conf in await self.client.async_get_configurations()]

    def _stable_handshake(
        self, key: tuple[str, str], age: timedelta | None, now: datetime
    ) -> datetime | None:
        """Turn the age of a handshake into a timestamp that holds still between polls."""
        if age is None:
            self._handshakes.pop(key, None)
            return None
        computed = (now - age).replace(microsecond=0)
        previous = self._handshakes.get(key)
        if previous is not None and abs(computed - previous) <= HANDSHAKE_STABLE_WINDOW:
            return previous
        self._handshakes[key] = computed
        return computed

    def _build_peer(
        self, tunnel: str, payload: dict[str, Any], restricted: bool, now: datetime
    ) -> PeerData | None:
        """Shape one peer payload, skipping an entry without a public key."""
        peer_id = _as_text(payload.get("id") or payload.get("PublicKey"))
        if peer_id is None:
            return None
        age = parse_handshake_age(payload.get("latest_handshake"))
        return PeerData(
            id=peer_id,
            name=str(payload.get("name") or "").strip(),
            tunnel=tunnel,
            # A restricted peer is not on the interface, so it cannot be connected
            connected=not restricted and str(payload.get("status")) == "running",
            restricted=restricted,
            handshake=self._stable_handshake((tunnel, peer_id), age, now),
            received=_as_float(payload.get("total_receive")) + _as_float(payload.get("cumu_receive")),
            sent=_as_float(payload.get("total_sent")) + _as_float(payload.get("cumu_sent")),
            endpoint=_as_text(payload.get("endpoint")),
            address=_as_text(payload.get("allowed_ip")),
            notes=_as_text(payload.get("notes")),
        )

    async def _async_build_tunnel(self, payload: dict[str, Any], realtime: bool, now: datetime) -> TunnelData:
        """Fetch the peers of one interface and shape the whole interface."""
        name = str(payload["Name"])
        usage = payload.get("DataUsage") or {}
        info = await self.client.async_get_configuration_info(name)
        peers: dict[str, PeerData] = {}
        for entries, restricted in (
            (info.get("configurationPeers"), False),
            (info.get("configurationRestrictedPeers"), True),
        ):
            for entry in entries or []:
                if not isinstance(entry, dict):
                    continue
                peer = self._build_peer(name, entry, restricted, now)
                if peer is not None:
                    peers[peer.id] = peer

        download: float | None = None
        upload: float | None = None
        enabled = bool(payload.get("Status"))
        if realtime and enabled:
            traffic = await self.client.async_get_realtime_traffic(name)
            download = traffic.get("recv")
            upload = traffic.get("sent")

        listen_port = str(payload.get("ListenPort") or "")
        return TunnelData(
            name=name,
            enabled=enabled,
            address=_as_text(payload.get("Address")),
            listen_port=int(listen_port) if listen_port.isdigit() else None,
            protocol=_as_text(payload.get("Protocol")),
            received=_as_float(usage.get("Receive")),
            sent=_as_float(usage.get("Sent")),
            download=download,
            upload=upload,
            peers=peers,
        )

    async def async_fetch(self, tunnels: list[str], realtime: bool) -> ServerData:
        now = dt_util.utcnow()
        if self._version is None:
            self._version = await self.client.async_get_version()
        shaped: dict[str, TunnelData] = {}
        for payload in await self.client.async_get_configurations():
            if tunnels and str(payload["Name"]) not in tunnels:
                continue
            tunnel = await self._async_build_tunnel(payload, realtime, now)
            shaped[tunnel.name] = tunnel

        # Peers that disappeared must not keep a stale handshake in memory
        live = {(tunnel.name, peer_id) for tunnel in shaped.values() for peer_id in tunnel.peers}
        for key in set(self._handshakes) - live:
            del self._handshakes[key]

        return ServerData(version=self._version, tunnels=shaped)

    async def async_set_tunnel(self, tunnel: str, enabled: bool) -> None:
        await self.client.async_toggle_configuration(tunnel)

    async def async_set_peer_access(self, tunnel: str, peer_id: str, allowed: bool) -> None:
        call = self.client.async_allow_peers if allowed else self.client.async_restrict_peers
        await call(tunnel, [peer_id])

    async def async_reset_peer(self, tunnel: str, peer_id: str) -> None:
        await self.client.async_reset_peer_data(tunnel, peer_id)
