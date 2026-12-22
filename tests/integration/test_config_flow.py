"""Tests of the config, reauth, reconfigure and options flows."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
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
from custom_components.vpn_monitor.providers import (
    ProviderCapabilities,
    VpnAuthError,
    VpnConnectionError,
    VpnProviderError,
)

from .conftest import URL, FakeProvider

SERVER_INPUT = {CONF_URL: URL, CONF_API_KEY: "key", CONF_VERIFY_SSL: True}


async def start(hass: HomeAssistant, provider: str = "wgdashboard") -> Any:
    """Walk the first step, where the kind of server is chosen."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    return await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_PROVIDER: provider})


async def test_user_flow(
    hass: HomeAssistant, mock_provider: FakeProvider, mock_setup_entry: AsyncMock
) -> None:
    result = await start(hass)
    assert result["step_id"] == "server"
    assert result["description_placeholders"]["provider"] == "Fake"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], SERVER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Fake wg.example.test:10086"
    assert result["data"] == {**SERVER_INPUT, CONF_PROVIDER: "wgdashboard"}
    # the tunnels the server holds are preselected
    assert result["options"] == {CONF_TUNNELS: ["wg0", "wg1"]}
    assert len(mock_setup_entry.mock_calls) == 1


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (VpnAuthError("no"), "invalid_auth"),
        (VpnConnectionError("no"), "cannot_connect"),
        (VpnProviderError("no"), "unknown"),
        (ValueError("no"), "invalid_target"),
    ],
)
async def test_user_flow_errors_then_recovers(
    hass: HomeAssistant,
    mock_provider: FakeProvider,
    mock_setup_entry: AsyncMock,
    error: Exception,
    expected: str,
) -> None:
    mock_provider.error = error
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], SERVER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": expected}

    mock_provider.error = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], SERVER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_rejects_a_second_entry_for_the_same_server(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    config_entry.add_to_hass(hass)
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], SERVER_INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_flow(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM

    mock_provider.error = VpnAuthError("still bad")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**SERVER_INPUT, CONF_API_KEY: "wrong"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    mock_provider.error = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**SERVER_INPUT, CONF_API_KEY: "fresh"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_API_KEY] == "fresh"
    # the flow schedules a reload: let it finish before the test ends
    await hass.async_block_till_done()


async def test_reconfigure_flow(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**SERVER_INPUT, CONF_VERIFY_SSL: False}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data[CONF_VERIFY_SSL] is False
    # the flow schedules a reload: let it finish before the test ends
    await hass.async_block_till_done()


async def test_reconfigure_flow_refuses_another_server(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    config_entry.add_to_hass(hass)
    mock_provider.data[CONF_URL] = "http://other.test:10086"
    result = await config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], SERVER_INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_server"


@pytest.mark.parametrize(
    ("error", "expected"),
    [(VpnConnectionError("no"), "cannot_connect"), (ValueError("no"), "invalid_target")],
)
async def test_reconfigure_flow_errors(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_provider: FakeProvider,
    error: Exception,
    expected: str,
) -> None:
    config_entry.add_to_hass(hass)
    mock_provider.error = error
    result = await config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], SERVER_INPUT)
    assert result["errors"] == {"base": expected}


async def test_options_flow(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    result = await hass.config_entries.options.async_init(setup_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_TUNNELS: ["wg0"], CONF_SCAN_INTERVAL: 30.0, CONF_REALTIME_TRAFFIC: True},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert setup_entry.options == {
        CONF_TUNNELS: ["wg0"],
        CONF_SCAN_INTERVAL: 30,
        CONF_REALTIME_TRAFFIC: True,
    }
    await hass.async_block_till_done()
    assert set(setup_entry.runtime_data.data.tunnels) == {"wg0"}


async def test_options_flow_keeps_the_known_tunnels_when_offline(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    mock_provider.error = VpnConnectionError("down")
    result = await hass.config_entries.options.async_init(setup_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["data_schema"]({})[CONF_TUNNELS] == ["wg0", "wg1"]


async def test_options_flow_of_a_single_tunnel_provider(
    hass: HomeAssistant, setup_entry: MockConfigEntry, mock_provider: FakeProvider
) -> None:
    """A provider with one tunnel and no throughput shows the interval only."""
    mock_provider.capability_override = ProviderCapabilities()
    result = await hass.config_entries.options.async_init(setup_entry.entry_id)
    fields = set(result["data_schema"]({}))
    assert fields == {CONF_SCAN_INTERVAL}

    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_SCAN_INTERVAL: 120.0})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    # the tunnels the entry already had are kept
    assert setup_entry.options[CONF_TUNNELS] == ["wg0", "wg1"]
    assert setup_entry.options[CONF_SCAN_INTERVAL] == 120


async def test_a_failed_attempt_says_why_in_the_log(
    hass: HomeAssistant,
    mock_provider: FakeProvider,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The form shows a generic reason; the log must carry the real one."""
    mock_provider.error = VpnConnectionError("192.168.0.4:1195: no answer")
    result = await start(hass)
    await hass.config_entries.flow.async_configure(result["flow_id"], SERVER_INPUT)
    assert "192.168.0.4:1195: no answer" in caplog.text
