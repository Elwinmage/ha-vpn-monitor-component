# VPN Monitor for Home Assistant

[![hacs][hacs-badge]][hacs]
[![release][release-badge]][release]

Follow the peers of your VPN servers in Home Assistant: who is connected, since
when, how much data they moved and from which public address. One integration,
one Lovelace card, several VPN technologies.

🇬🇧 English · [🇫🇷 Français](doc/fr/README.fr.md) · [🇩🇪 Deutsch](doc/de/README.de.md) ·
[🇪🇸 Español](doc/es/README.es.md) · [🇮🇹 Italiano](doc/it/README.it.md) ·
[🇳🇱 Nederlands](doc/nl/README.nl.md) · [🇵🇱 Polski](doc/pl/README.pl.md) ·
[🇵🇹 Português](doc/pt/README.pt.md)

## Supported servers

| Connector | Reads | Can also |
| --- | --- | --- |
| **WireGuard**, through [WGDashboard] | every peer, connected or not | start and stop an interface, block and allow a peer, reset its counters, measure the instant throughput |
| **OpenVPN**, management interface | the connected clients | disconnect a client |
| **OpenVPN**, status file | the connected clients | — |

Entities are only created for what a connector actually supports, so a status
file gives sensors and nothing that pretends to act on the server.

Add one entry per server; a Home Assistant with a WireGuard server and two
OpenVPN servers holds three entries and one card can show any of them.

## Requirements

- Home Assistant 2026.9.0 or newer
- For WireGuard: WGDashboard 4.x reachable from Home Assistant (default port
  `10086`) and an API key, created in **Settings** → **API Keys**
- For OpenVPN through the management interface, in the server configuration:

  ```
  # bound to the address Home Assistant reaches, never to 0.0.0.0
  management 192.168.0.10 5555 /etc/openvpn/management-password
  ```

  The password file holds it on the first line. The management interface can
  control the server, so keep it on the trusted network and set that password.

- For OpenVPN through the status file, in the server configuration:

  ```
  status /var/log/openvpn/status.log 10
  status-version 2
  ```

  The file must be readable by Home Assistant, which means both run on the same
  machine or the file is shared. Otherwise use the management interface.

## Installation

Through the Home Assistant Marketplace (HACS): add this repository as a custom
repository of type *Integration*, download **VPN Monitor**, restart Home
Assistant, then add the integration from **Settings → Devices & services**.

Manually: copy `custom_components/vpn_monitor` into your `config` folder and
restart. In a development checkout, build the card first with
`npm ci && npm run build` in `card/`; the integration serves it itself, so
there is no Lovelace resource to declare.

## Configuration

The flow asks which kind of server this is, then how to reach it. Afterwards,
**Configure** offers what the connector supports:

| Option | Default | Notes |
| --- | --- | --- |
| Monitored tunnels | all those found | WireGuard only, which has several interfaces |
| Polling interval | 60 s | 10 s to 3600 s |
| Instant throughput | off | WireGuard only; WGDashboard measures it over one second, so each poll takes one extra second per tunnel that is up |

The address and the credentials can be changed later with **Reconfigure**.

## Devices and entities

Three device levels: the server, its tunnels (a WireGuard interface, an OpenVPN
instance) and their peers.

| Level | Entities |
| --- | --- |
| Server | connected peers, peers, tunnels (diagnostic), refresh (config) |
| Tunnel | tunnel switch, connected peers, peers, received, sent, download, upload, address and listen port (diagnostic) |
| Peer | connected, connected since, received, sent, access switch, endpoint and address (diagnostic), reset counters and disconnect (config) |

Counters are reported in GiB. A WireGuard peer counts as connected when its last
handshake is under three minutes old, the rule WGDashboard itself applies; an
OpenVPN client counts as connected while it is in the status output.

Two details worth knowing:

- An OpenVPN client that disconnects **leaves the status output**. Every client
  seen once is kept and reported as disconnected, and the devices of a previous
  run are read back at startup, so the list survives a restart.
- **Reset counters**, on WireGuard, makes WGDashboard block and allow the peer
  again, so the peer reconnects right after. The button is disabled by default.

## The card

Add the **VPN Monitor** card from the card picker and select the device of a
server. In YAML:

```yaml
type: custom:vpn-monitor-card
device_id: 0a1b2c3d4e5f...   # the server device
title: VPN
tunnels: [wg0]               # all polled tunnels when absent
sort: status                 # status | name | traffic | handshake
show_restricted: false
show_details: true           # public endpoint and addresses
show_controls: true          # tunnel and access switches
default_state: expanded      # expanded | collapsed
```

The header carries a refresh control, which presses the refresh button of the
integration: the server is polled at once instead of at the next interval.

Clicking the header folds the card; clicking a peer opens its entity. The card
reads its data from the `server`, `key`, `provider`, `tunnel` and `peer`
attributes the integration puts on every entity, so it does not depend on entity
ids or on the language of the interface.

## Privacy

WGDashboard returns the whole peer row, including the WireGuard private key and
the preshared key of each peer. The client drops both as soon as the response
arrives, so they never reach the states, the debug logs or the diagnostics.
Diagnostics also redact the credentials, the peer identifiers and names, the
public endpoints and the notes.

## Development

```bash
pre-commit install            # hooks bring their own dependencies
python -m pytest tests/integration --cov --cov-config=.coveragerc
npm ci --prefix card && npm --prefix card run build
npm --prefix card test              # builds the card, then renders it in a DOM
python scripts/generate_brand.py   # regenerate the brand images
```

Coverage must stay at 100 %; its reports land in `reports/`. Adding a VPN
technology means one file in `custom_components/vpn_monitor/providers/`: shape
what the server says into the models of `models.py`, declare what it can do in
its capabilities, and the entities, the options and the card follow.

[WGDashboard]: https://github.com/donaldzou/WGDashboard
[hacs]: https://github.com/hacs/integration
[hacs-badge]: https://img.shields.io/badge/HACS-Custom-41BDF5.svg
[release]: https://github.com/Elwinmage/ha-vpn-monitor-component/releases
[release-badge]: https://img.shields.io/github/v/release/Elwinmage/ha-vpn-monitor-component
