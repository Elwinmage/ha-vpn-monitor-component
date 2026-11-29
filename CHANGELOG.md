# Changelog

## UNRELEASED

- First version, as **VPN Monitor**: one integration for several VPN
  technologies, with a Lovelace card.
- Connectors: WireGuard through WGDashboard, OpenVPN through its management
  interface, OpenVPN through its status file. Each declares what it supports and
  the entities, the options and the card follow.
- Three device levels: server, tunnel, peer. Entities carry `server`, `key`,
  `provider`, `tunnel` and `peer` markers so the card never depends on entity
  ids or on the language of the interface.
- An OpenVPN client that disconnects leaves the status output: every client seen
  once is kept, and the devices of a previous run are read back at startup.
- A refresh button on the server device, and the matching control in the card
  header: it polls at once, without the debounce of `homeassistant.update_entity`.
- WireGuard private keys and preshared keys are dropped as soon as WGDashboard
  answers; diagnostics redact credentials, peer identifiers and names, public
  endpoints and notes.
- The card is bundled with esbuild and has a smoke test: the bundle is loaded in
  a DOM and rendered.
- Brand images (icon, wordmark, light and dark) and the script that generates them.
- Requires Home Assistant 2026.9.0 or newer: the device tree uses `via_device_id`
  (`via_device` is deprecated) and the config flow uses `probatio`, which
  replaced `voluptuous` in that release.
