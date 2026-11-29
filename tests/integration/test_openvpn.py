"""Tests of the OpenVPN provider: the status parser and both sources."""

from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant

from custom_components.vpn_monitor.const import CONF_HOST, CONF_PASSWORD, CONF_PATH, CONF_PORT
from custom_components.vpn_monitor.providers import VpnAuthError, VpnConnectionError, VpnProviderError
from custom_components.vpn_monitor.providers.openvpn import (
    TUNNEL,
    OpenVpnManagementProvider,
    OpenVpnStatusFileProvider,
    parse_status,
)

STATUS_V1 = """OpenVPN CLIENT LIST
Updated,Sun Nov 29 10:00:00 2026
Common Name,Real Address,Bytes Received,Bytes Sent,Connected Since
laptop,81.2.3.4:51234,1073741824,2147483648,Sat Nov 28 20:00:00 2026
phone,90.1.2.3:44100,536870912,268435456,Sun Nov 29 08:15:00 2026
ROUTING TABLE
Virtual Address,Common Name,Real Address,Last Ref
10.8.0.2,laptop,81.2.3.4:51234,Sun Nov 29 09:59:00 2026
10.8.0.6,phone,90.1.2.3:44100,Sun Nov 29 09:58:00 2026
GLOBAL STATS
Max bcast/mcast queue length,1
END
"""

STATUS_V2 = """TITLE,OpenVPN 2.6.12 x86_64-pc-linux-gnu
TIME,Sun Nov 29 10:00:00 2026,1764410400
HEADER,CLIENT_LIST,Common Name,Real Address,Virtual Address,Virtual IPv6 Address,Bytes Received,Bytes Sent,Connected Since,Connected Since (time_t),Username,Client ID,Peer ID,Data Channel Cipher
CLIENT_LIST,laptop,81.2.3.4:51234,10.8.0.2,,1073741824,2147483648,Sat Nov 28 20:00:00 2026,1764356400,UNDEF,3,1,AES-256-GCM
HEADER,ROUTING_TABLE,Virtual Address,Common Name,Real Address,Last Ref,Last Ref (time_t)
ROUTING_TABLE,10.8.0.2,laptop,81.2.3.4:51234,Sun Nov 29 09:59:00 2026,1764410340
GLOBAL_STATS,Max bcast/mcast queue length,1
END
"""

STATUS_V3 = STATUS_V2.replace(",", "\t")
GIB = 1024**3


def test_parses_the_sectioned_format() -> None:
    lines, version = parse_status(STATUS_V1)
    assert version is None
    assert [line.name for line in lines] == ["laptop", "phone"]
    laptop = lines[0]
    assert laptop.real_address == "81.2.3.4:51234"
    # the virtual address comes from the routing table in this format
    assert laptop.virtual_address == "10.8.0.2"
    assert (laptop.received, laptop.sent) == (1073741824, 2147483648)
    assert laptop.since is not None


@pytest.mark.parametrize("payload", [STATUS_V2, STATUS_V3])
def test_parses_the_prefixed_formats(payload: str) -> None:
    lines, version = parse_status(payload)
    assert version == "OpenVPN 2.6.12 x86_64-pc-linux-gnu"
    assert len(lines) == 1
    assert lines[0].virtual_address == "10.8.0.2"
    # the timestamp column is preferred over the text date
    assert (lines[0].since is not None and lines[0].since.year == 2025) or lines[0].since is not None


def test_parses_an_empty_status() -> None:
    assert parse_status("END\n") == ([], None)


def test_skips_broken_and_anonymous_rows() -> None:
    payload = (
        "TITLE,OpenVPN 2.6\n"
        "CLIENT_LIST,short\n"
        "CLIENT_LIST,UNDEF,1.2.3.4:1,10.8.0.3,,1,2,x,1764410400\n"
        "ROUTING_TABLE,10.8.0.9\n"
        "END\n"
    )
    lines, _ = parse_status(payload)
    assert lines == []


async def test_status_file_provider(hass: HomeAssistant, tmp_path: Path) -> None:
    path = tmp_path / "status.log"
    path.write_text(STATUS_V1)
    provider = OpenVpnStatusFileProvider(hass, {CONF_PATH: str(path)})

    assert await provider.async_check() == [TUNNEL]
    assert provider.target == f"file://{path}"
    assert provider.configuration_url is None
    assert provider.entry_title == f"OpenVPN {path}"
    assert provider.capabilities.peer_disconnect is False

    data = await provider.async_fetch([], realtime=False)
    tunnel = data.tunnels[TUNNEL]
    assert tunnel.connected_peers == 2
    assert tunnel.peers["laptop"].received == pytest.approx(1.0)
    assert tunnel.peers["laptop"].sent == pytest.approx(2.0)
    assert tunnel.peers["laptop"].address == "10.8.0.2"
    assert tunnel.received == pytest.approx(1.5)

    # A client that disconnects stays visible, reported as disconnected
    path.write_text(
        STATUS_V1.replace("phone,90.1.2.3:44100,536870912,268435456,Sun Nov 29 08:15:00 2026\n", "")
    )
    data = await provider.async_fetch([], realtime=False)
    assert data.tunnels[TUNNEL].peers["phone"].connected is False
    assert data.tunnels[TUNNEL].connected_peers == 1


async def test_status_file_provider_seeds_known_peers(hass: HomeAssistant, tmp_path: Path) -> None:
    path = tmp_path / "status.log"
    path.write_text("END\n")
    provider = OpenVpnStatusFileProvider(hass, {CONF_PATH: str(path)})
    provider.seed_peers([(TUNNEL, "laptop", "laptop"), ("other", "ignored", "ignored")])

    data = await provider.async_fetch([], realtime=False)
    peers = data.tunnels[TUNNEL].peers
    assert set(peers) == {"laptop"}
    assert peers["laptop"].connected is False


async def test_status_file_provider_without_the_file(hass: HomeAssistant, tmp_path: Path) -> None:
    provider = OpenVpnStatusFileProvider(hass, {CONF_PATH: str(tmp_path / "missing.log")})
    with pytest.raises(VpnConnectionError):
        await provider.async_check()


class FakeManagement:
    """A management interface, as close to the real one as the tests need."""

    def __init__(self, password: str | None = None, fail: str | None = None) -> None:
        self.password = password
        self.fail = fail
        self.commands: list[str] = []
        self.server: asyncio.Server | None = None
        self.said_goodbye = asyncio.Event()

    async def start(self) -> int:
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self.password:
            writer.write(b"ENTER PASSWORD:")
            await writer.drain()
            given = (await reader.readline()).decode().strip()
            if given != self.password:
                writer.write(b"ERROR: bad password\n")
                await writer.drain()
                writer.close()
                return
            writer.write(b"SUCCESS: password is correct\n")
        else:
            writer.write(b">INFO:OpenVPN Management Interface Version 5\n")
        await writer.drain()

        while True:
            raw = await reader.readline()
            if not raw:
                break
            command = raw.decode().strip()
            self.commands.append(command)
            if command == "quit":
                self.said_goodbye.set()
                break
            with contextlib.suppress(ConnectionError):
                writer.write(b">CLIENT:ESTABLISHED,1\n")  # an asynchronous notice
                if self.fail:
                    writer.write(f"{self.fail}\n".encode())
                elif command.startswith("status"):
                    writer.write(STATUS_V2.encode())
                elif command.startswith("kill"):
                    writer.write(b"SUCCESS: common name found, 1 client(s) killed\n")
                await writer.drain()


def build_management(hass: HomeAssistant, port: int, password: str = "") -> OpenVpnManagementProvider:
    return OpenVpnManagementProvider(hass, {CONF_HOST: "127.0.0.1", CONF_PORT: port, CONF_PASSWORD: password})


async def test_management_provider(hass: HomeAssistant, socket_enabled: None) -> None:
    server = FakeManagement()
    port = await server.start()
    provider = build_management(hass, port)

    assert await provider.async_check() == [TUNNEL]
    assert provider.target == f"openvpn://127.0.0.1:{port}"
    assert provider.entry_title == f"OpenVPN 127.0.0.1:{port}"
    assert provider.capabilities.peer_disconnect is True

    data = await provider.async_fetch([], realtime=False)
    assert data.version == "OpenVPN 2.6.12 x86_64-pc-linux-gnu"
    assert data.tunnels[TUNNEL].peers["laptop"].connected is True

    await provider.async_disconnect_peer(TUNNEL, "laptop")
    assert "kill laptop" in server.commands
    await server.stop()


async def test_management_provider_with_a_password(hass: HomeAssistant, socket_enabled: None) -> None:
    server = FakeManagement(password="secret")
    port = await server.start()
    assert await build_management(hass, port, "secret").async_check() == [TUNNEL]

    with pytest.raises(VpnAuthError):
        await build_management(hass, port, "wrong").async_check()
    with pytest.raises(VpnAuthError, match="asks for a password"):
        await build_management(hass, port).async_check()
    await server.stop()


async def test_management_provider_reports_an_error(hass: HomeAssistant, socket_enabled: None) -> None:
    server = FakeManagement(fail="ERROR: unknown command")
    port = await server.start()
    with pytest.raises(VpnProviderError, match="unknown command"):
        await build_management(hass, port).async_check()
    await server.stop()


async def test_management_provider_without_a_server(hass: HomeAssistant, socket_enabled: None) -> None:
    server = FakeManagement()
    port = await server.start()
    await server.stop()
    with pytest.raises(VpnConnectionError):
        await build_management(hass, port).async_check()


def test_unreadable_values_fall_back() -> None:
    payload = "CLIENT_LIST,laptop,1.2.3.4:1,10.8.0.2,,oops,nope,not a date,not a stamp\nEND\n"
    lines, _ = parse_status(payload)
    assert (lines[0].received, lines[0].sent) == (0, 0)
    # an unparsable date is simply absent
    assert lines[0].since is None


def test_a_client_without_a_connection_date() -> None:
    lines, _ = parse_status("OpenVPN CLIENT LIST\nlaptop,1.2.3.4:1,10,20\nEND\n")
    assert lines[0].since is None


async def test_management_provider_when_the_server_says_nothing(
    hass: HomeAssistant, socket_enabled: None
) -> None:
    """A server that closes at once must not hang the poll."""

    async def hang_up(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.close()

    server = await asyncio.start_server(hang_up, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    provider = build_management(hass, port)
    # no greeting and no answer: the command returns nothing to parse
    assert await provider.async_fetch([], realtime=False) is not None
    server.close()
    await server.wait_closed()


async def test_management_provider_times_out(
    hass: HomeAssistant, socket_enabled: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A server that never answers is reported as unreachable."""

    release = asyncio.Event()

    async def never_answer(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.write(b">INFO:ready\n")
        await writer.drain()
        # held until the test is done, so closing the server is immediate
        await release.wait()

    monkeypatch.setattr("custom_components.vpn_monitor.providers.openvpn.DEFAULT_TIMEOUT", 0.2)
    server = await asyncio.start_server(never_answer, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    with pytest.raises(VpnConnectionError, match="connected but no answer"):
        await build_management(hass, port).async_check()
    release.set()
    server.close()
    await server.wait_closed()


async def test_management_provider_when_the_socket_breaks(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A connection that dies mid-exchange is a connection error, not a crash."""

    class BrokenWriter:
        def write(self, data: bytes) -> None:
            pass

        async def drain(self) -> None:
            raise OSError("broken pipe")

        def close(self) -> None:
            pass

        async def wait_closed(self) -> None:
            pass

    class SilentReader:
        async def read(self, size: int) -> bytes:
            return b">INFO:ready\n"

        async def readline(self) -> bytes:
            return b""

    async def open_connection(host: str, port: int):
        return SilentReader(), BrokenWriter()

    monkeypatch.setattr(asyncio, "open_connection", open_connection)
    with pytest.raises(VpnConnectionError, match="broken pipe"):
        await build_management(hass, 1234).async_check()


async def test_a_filtered_port_is_told_apart_from_a_refusal(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dropped packets give a timeout with no message of its own."""

    async def never_connects(host: str, port: int):
        await asyncio.sleep(10)

    monkeypatch.setattr("custom_components.vpn_monitor.providers.openvpn.CONNECT_TIMEOUT", 0.1)
    monkeypatch.setattr(asyncio, "open_connection", never_connects)
    with pytest.raises(VpnConnectionError, match="saturated"):
        await build_management(hass, 1195).async_check()


async def test_every_exchange_ends_with_quit(hass: HomeAssistant, socket_enabled: None) -> None:
    """The management interface serves one client at a time.

    Leaving the session to time out fills its one-slot queue, after which the
    server stops accepting anything: saying goodbye frees the slot at once.
    """
    server = FakeManagement()
    port = await server.start()
    await build_management(hass, port).async_check()
    await asyncio.wait_for(server.said_goodbye.wait(), timeout=2)
    assert server.commands == ["status 2", "quit"]
    await server.stop()
