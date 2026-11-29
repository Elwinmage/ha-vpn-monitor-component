"""OpenVPN, read from its status output.

Two sources, one parser: the management interface over TCP, which works from
another machine, and the status file, when Home Assistant can read it.

The status output only lists *connected* clients, so a client that disconnects
would simply vanish. Every client seen once is therefore kept and reported as
disconnected, which is what the status file alone cannot tell.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar

import probatio
from homeassistant.core import HomeAssistant
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util import dt as dt_util

from ..const import CONF_HOST, CONF_PASSWORD, CONF_PATH, CONF_PORT, DEFAULT_TIMEOUT
from ..models import PeerData, ServerData, TunnelData
from . import (
    ProviderCapabilities,
    VpnAuthError,
    VpnConnectionError,
    VpnProvider,
    VpnProviderError,
)

_LOGGER = logging.getLogger(__name__)

DEFAULT_MANAGEMENT_PORT = 5555
# A TCP connection on a local network is immediate; waiting longer only delays
# the verdict when packets are being dropped
CONNECT_TIMEOUT = 5
DEFAULT_STATUS_PATH = "/var/log/openvpn/status.log"
# One tunnel per server: an OpenVPN instance serves a single virtual network
TUNNEL = "openvpn"
GIB = 1024**3


@dataclass(frozen=True)
class StatusLine:
    """One connected client, as the status output describes it."""

    name: str
    real_address: str | None
    virtual_address: str | None
    received: int
    sent: int
    since: datetime | None


def _as_int(value: str) -> int:
    try:
        return int(value.strip())
    except (TypeError, ValueError):
        return 0


def _as_datetime(value: str | None) -> datetime | None:
    """Parse the two date forms OpenVPN writes, local time then UTC."""
    if not value:
        return None
    text = value.strip()
    if text.isdigit():
        return dt_util.utc_from_timestamp(int(text))
    # "Sat Nov 28 20:00:00 2026", written in the local time of the server
    with contextlib.suppress(ValueError):
        return dt_util.as_utc(
            datetime.strptime(text, "%a %b %d %H:%M:%S %Y").replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)
        )
    return dt_util.parse_datetime(text)


def parse_status(payload: str) -> tuple[list[StatusLine], str | None]:
    """Return the connected clients and the server version.

    Handles the three formats: the sectioned one of `status-version 1` and the
    prefixed ones of versions 2 and 3, comma or tab separated.
    """
    clients: dict[str, dict[str, Any]] = {}
    routes: dict[str, str] = {}
    version: str | None = None
    section: str | None = None

    for raw in payload.splitlines():
        line = raw.rstrip("\r")
        if not line or line == "END":
            continue
        fields = line.split("\t") if "\t" in line else line.split(",")
        head = fields[0].strip()

        if head in ("OpenVPN CLIENT LIST", "CLIENT LIST"):
            section = "clients"
            continue
        if head == "ROUTING TABLE":
            section = "routes"
            continue
        if head in ("GLOBAL STATS", "GLOBAL_STATS"):
            section = None
            continue
        if head == "TITLE":
            version = fields[1].strip() if len(fields) > 1 else None
            continue
        if head in ("Updated", "TIME", "HEADER"):
            continue
        # Column headers of the sectioned format
        if head in ("Common Name", "Virtual Address"):
            continue

        if head == "CLIENT_LIST" or (section == "clients" and head != "CLIENT_LIST"):
            # version 2/3: CLIENT_LIST,name,real,virtual,virtual6,rx,tx,since,since_t,…
            # version 1: name,real,rx,tx,since
            values = fields[1:] if head == "CLIENT_LIST" else fields
            if len(values) < 4:
                continue
            if head == "CLIENT_LIST":
                name, real, virtual = values[0].strip(), values[1].strip(), values[2].strip()
                received, sent = _as_int(values[4]), _as_int(values[5])
                since = _as_datetime(values[7] if len(values) > 7 else values[6])
            else:
                name, real, virtual = values[0].strip(), values[1].strip(), ""
                received, sent = _as_int(values[2]), _as_int(values[3])
                since = _as_datetime(values[4] if len(values) > 4 else None)
            if not name or name == "UNDEF":
                continue
            clients[name] = {
                "real": real or None,
                "virtual": virtual or None,
                "received": received,
                "sent": sent,
                "since": since,
            }
            continue

        if head == "ROUTING_TABLE" or section == "routes":
            # ROUTING_TABLE,virtual,name,real,last_ref[,last_ref_t] — or the same without prefix
            values = fields[1:] if head == "ROUTING_TABLE" else fields
            if len(values) < 2:
                continue
            virtual, name = values[0].strip(), values[1].strip()
            if name and virtual:
                routes.setdefault(name, virtual)

    lines = []
    for name, data in clients.items():
        lines.append(
            StatusLine(
                name=name,
                real_address=data["real"],
                virtual_address=data["virtual"] or routes.get(name),
                received=data["received"],
                sent=data["sent"],
                since=data["since"],
            )
        )
    return lines, version


class OpenVpnBase(VpnProvider):
    """Shared shaping of the status output; subclasses bring the source."""

    default_capabilities: ClassVar[ProviderCapabilities] = ProviderCapabilities()

    def __init__(self, hass: HomeAssistant, data: dict[str, Any]) -> None:
        super().__init__(hass, data)
        # Every client seen once, so a disconnected one stays visible
        self._known: dict[str, str] = {}

    def seed_peers(self, peers: list[tuple[str, str, str]]) -> None:
        for tunnel, peer_id, name in peers:
            if tunnel == TUNNEL:
                self._known[peer_id] = name or peer_id

    async def _async_read_status(self) -> str:
        """Return the raw status output of the server."""
        raise NotImplementedError

    async def async_check(self) -> list[str]:
        await self._async_read_status()
        return [TUNNEL]

    async def async_fetch(self, tunnels: list[str], realtime: bool) -> ServerData:
        payload = await self._async_read_status()
        lines, version = parse_status(payload)

        peers: dict[str, PeerData] = {}
        received = sent = 0.0
        for line in lines:
            self._known[line.name] = line.name
            peers[line.name] = PeerData(
                id=line.name,
                name=line.name,
                tunnel=TUNNEL,
                connected=True,
                handshake=line.since,
                received=line.received / GIB,
                sent=line.sent / GIB,
                endpoint=line.real_address,
                address=line.virtual_address,
            )
            received += line.received / GIB
            sent += line.sent / GIB

        # Clients known from earlier runs that are not connected right now
        for peer_id, name in self._known.items():
            peers.setdefault(
                peer_id,
                PeerData(id=peer_id, name=name, tunnel=TUNNEL, connected=False),
            )

        return ServerData(
            version=version,
            tunnels={
                TUNNEL: TunnelData(
                    name=TUNNEL,
                    enabled=True,
                    received=received,
                    sent=sent,
                    peers=peers,
                )
            },
        )


class OpenVpnManagementProvider(OpenVpnBase):
    """OpenVPN read through its management interface, over TCP."""

    key: ClassVar[str] = "openvpn"
    label: ClassVar[str] = "OpenVPN"
    default_capabilities: ClassVar[ProviderCapabilities] = ProviderCapabilities(peer_disconnect=True)

    @classmethod
    def config_schema(cls) -> probatio.Schema:
        return probatio.Schema(
            {
                probatio.Required(CONF_HOST, default="127.0.0.1"): TextSelector(),
                probatio.Required(CONF_PORT, default=DEFAULT_MANAGEMENT_PORT): NumberSelector(
                    NumberSelectorConfig(min=1, max=65535, mode=NumberSelectorMode.BOX)
                ),
                probatio.Optional(CONF_PASSWORD, default=""): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            }
        )

    @property
    def target(self) -> str:
        return f"openvpn://{self.data[CONF_HOST]}:{int(self.data[CONF_PORT])}"

    async def _async_command(self, command: str, terminator: str = "END") -> str:
        """Run one management command and return its answer."""
        host, port = self.data[CONF_HOST], int(self.data[CONF_PORT])
        password = self.data.get(CONF_PASSWORD) or ""
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port), timeout=CONNECT_TIMEOUT
            )
        except TimeoutError as err:
            # No refusal and no acceptance: the packets are going nowhere
            raise VpnConnectionError(
                f"{host}:{port}: no connection within {CONNECT_TIMEOUT}s. The port is "
                "filtered, the host is unreachable, or the management interface is "
                "saturated: it accepts one client at a time, and connections left open "
                "fill its queue (ss -lntp shows a Recv-Q above zero)"
            ) from err
        except OSError as err:
            raise VpnConnectionError(f"{host}:{port}: {err}") from err

        try:
            async with asyncio.timeout(DEFAULT_TIMEOUT):
                # The password prompt comes without a newline, so read what
                # arrives rather than waiting for a complete line
                greeting = b""
                while b"\n" not in greeting and b"ENTER PASSWORD" not in greeting:
                    chunk = await reader.read(256)
                    if not chunk:
                        break
                    greeting += chunk
                if b"ENTER PASSWORD" in greeting:
                    if not password:
                        raise VpnAuthError("the management interface asks for a password")
                    writer.write(f"{password}\n".encode())
                    await writer.drain()
                    answer = await reader.readline()
                    if b"SUCCESS" not in answer:
                        raise VpnAuthError("the management interface refused the password")

                writer.write(f"{command}\n".encode())
                await writer.drain()

                lines: list[str] = []
                while True:
                    raw = await reader.readline()
                    if not raw:
                        break
                    line = raw.decode(errors="replace").rstrip("\n")
                    # Asynchronous notifications are not part of an answer
                    if line.startswith(">"):
                        continue
                    if line.startswith("ERROR:"):
                        raise VpnProviderError(line)
                    lines.append(line)
                    if line.startswith(terminator) or line.startswith("SUCCESS:"):
                        break
                return "\n".join(lines)
        except (VpnProviderError, TimeoutError) as err:
            if isinstance(err, TimeoutError):
                # Connected, but silent: the management interface only talks to
                # one client at a time, so another session may hold it
                raise VpnConnectionError(
                    f"{host}:{port}: connected but no answer within {DEFAULT_TIMEOUT}s, "
                    "another client may be holding the management interface"
                ) from err
            raise
        except OSError as err:
            raise VpnConnectionError(f"{host}:{port}: {err}") from err
        finally:
            # The management interface serves one client at a time: say goodbye so
            # it frees the session now rather than when it notices the closed socket
            with contextlib.suppress(OSError, RuntimeError, TimeoutError):
                writer.write(b"quit\n")
                # drained, so the goodbye really leaves before the socket closes
                await asyncio.wait_for(writer.drain(), timeout=1)
            writer.close()
            with contextlib.suppress(OSError, asyncio.TimeoutError):
                await writer.wait_closed()

    async def _async_read_status(self) -> str:
        return await self._async_command("status 2")

    async def async_disconnect_peer(self, tunnel: str, peer_id: str) -> None:
        await self._async_command(f"kill {peer_id}", terminator="SUCCESS:")


class OpenVpnStatusFileProvider(OpenVpnBase):
    """OpenVPN read from the status file it writes."""

    key: ClassVar[str] = "openvpn_status"
    label: ClassVar[str] = "OpenVPN"
    default_capabilities: ClassVar[ProviderCapabilities] = ProviderCapabilities()

    @classmethod
    def config_schema(cls) -> probatio.Schema:
        return probatio.Schema({probatio.Required(CONF_PATH, default=DEFAULT_STATUS_PATH): TextSelector()})

    @property
    def target(self) -> str:
        return f"file://{self.data[CONF_PATH]}"

    def _read(self) -> str:
        path = Path(self.data[CONF_PATH])
        try:
            return path.read_text(errors="replace")
        except OSError as err:
            raise VpnConnectionError(f"{path}: {err}") from err

    async def _async_read_status(self) -> str:
        return await self.hass.async_add_executor_job(self._read)
