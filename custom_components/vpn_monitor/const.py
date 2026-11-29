"""Constants for the VPN Monitor integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "vpn_monitor"

CONF_PROVIDER: Final = "provider"
CONF_URL: Final = "url"
CONF_API_KEY: Final = "api_key"
CONF_VERIFY_SSL: Final = "verify_ssl"
CONF_TUNNELS: Final = "tunnels"
CONF_HOST: Final = "host"
CONF_PORT: Final = "port"
CONF_PASSWORD: Final = "password"
CONF_PATH: Final = "path"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_REALTIME_TRAFFIC: Final = "realtime_traffic"

DEFAULT_SCAN_INTERVAL: Final = 60
MIN_SCAN_INTERVAL: Final = 10
MAX_SCAN_INTERVAL: Final = 3600
DEFAULT_TIMEOUT: Final = 30

# A recomputed handshake timestamp drifts by a few seconds between polls; keep the
# previous value below this threshold so the recorder does not store the jitter
HANDSHAKE_STABLE_WINDOW: Final = timedelta(seconds=30)

RESET_MODE_TOTAL: Final = "total"
