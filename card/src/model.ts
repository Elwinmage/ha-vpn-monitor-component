// Builds the card model from the states of the vpn_monitor integration.
//
// Entities carry three markers so the model never depends on a translated
// entity_id: "server" (the config entry), "key" (the technical entity key) and,
// where relevant, "tunnel" and "peer".

import type { HassEntity, HomeAssistant, PeerSort, VpnMonitorCardConfig } from "./types";

const PLATFORM = "vpn_monitor";
const UNKNOWN = new Set(["unknown", "unavailable", ""]);

export interface PeerModel {
  id: string;
  name: string;
  connected?: boolean;
  restricted: boolean;
  handshake?: string;
  received?: number;
  sent?: number;
  endpoint?: string;
  allowedIp?: string;
  connectedEntity?: string;
  accessEntity?: string;
}

export interface TunnelModel {
  name: string;
  enabled?: boolean;
  switchEntity?: string;
  connectedPeers?: number;
  totalPeers?: number;
  received?: number;
  sent?: number;
  download?: number;
  upload?: number;
  address?: string;
  listenPort?: string;
  peers: PeerModel[];
}

export interface ServerModel {
  server: string;
  name: string;
  refreshEntity?: string;
  version?: string;
  available: boolean;
  connectedPeers?: number;
  totalPeers?: number;
  tunnels: TunnelModel[];
}

function stateNumber(entity?: HassEntity): number | undefined {
  if (!entity || UNKNOWN.has(entity.state)) return undefined;
  const value = Number(entity.state);
  return Number.isFinite(value) ? value : undefined;
}

function stateText(entity?: HassEntity): string | undefined {
  if (!entity || UNKNOWN.has(entity.state)) return undefined;
  return entity.state;
}

/** Every state of the integration, optionally restricted to one config entry. */
function entities(hass: HomeAssistant, server?: string): HassEntity[] {
  const result: HassEntity[] = [];
  for (const [entityId, registry] of Object.entries(hass.entities)) {
    if (registry.platform !== PLATFORM) continue;
    const state = hass.states[entityId];
    if (!state?.attributes?.key) continue;
    if (server && state.attributes.server !== server) continue;
    result.push(state);
  }
  return result;
}

/** Config entry of the device selected in the editor, or the first one found. */
export function resolveServer(hass: HomeAssistant, config?: VpnMonitorCardConfig): string | undefined {
  if (config?.server) return config.server;
  if (config?.device_id) {
    for (const [entityId, registry] of Object.entries(hass.entities)) {
      if (registry.platform !== PLATFORM || registry.device_id !== config.device_id) continue;
      const server = hass.states[entityId]?.attributes?.server;
      if (server) return server as string;
    }
  }
  return entities(hass)[0]?.attributes?.server as string | undefined;
}

export function firstDevice(hass: HomeAssistant): string | undefined {
  for (const [entityId, registry] of Object.entries(hass.entities)) {
    if (registry.platform !== PLATFORM) continue;
    // The hub entities are the ones without a tunnel marker
    if (hass.states[entityId]?.attributes?.tunnel === undefined) return registry.device_id;
  }
  return undefined;
}

/** Name of the device an entity belongs to: the name of the peer or interface. */
function deviceName(hass: HomeAssistant, entityId: string): string | undefined {
  const deviceId = hass.entities[entityId]?.device_id;
  if (!deviceId) return undefined;
  const device = hass.devices[deviceId];
  return device ? (device.name_by_user ?? device.name ?? undefined) : undefined;
}

function sortPeers(peers: PeerModel[], sort: PeerSort): PeerModel[] {
  const byName = (a: PeerModel, b: PeerModel) => a.name.localeCompare(b.name);
  const copy = [...peers];
  switch (sort) {
    case "status":
      return copy.sort((a, b) => Number(b.connected ?? false) - Number(a.connected ?? false) || byName(a, b));
    case "traffic":
      return copy.sort(
        (a, b) => (b.received ?? 0) + (b.sent ?? 0) - ((a.received ?? 0) + (a.sent ?? 0)) || byName(a, b),
      );
    case "handshake":
      return copy.sort((a, b) => (b.handshake ?? "").localeCompare(a.handshake ?? "") || byName(a, b));
    default:
      return copy.sort(byName);
  }
}

export function buildModel(hass: HomeAssistant, config: VpnMonitorCardConfig): ServerModel | undefined {
  const server = resolveServer(hass, config);
  if (!server) return undefined;

  const states = entities(hass, server);
  if (!states.length) return undefined;

  const hub = new Map<string, HassEntity>();
  const tunnels = new Map<string, Map<string, HassEntity>>();
  const peers = new Map<string, Map<string, Map<string, HassEntity>>>();
  const names = new Map<string, string>();

  for (const state of states) {
    const { key, tunnel, peer: publicKey } = state.attributes;
    if (tunnel === undefined) {
      hub.set(key, state);
      continue;
    }
    if (publicKey === undefined) {
      if (!tunnels.has(tunnel)) tunnels.set(tunnel, new Map());
      tunnels.get(tunnel)!.set(key, state);
      continue;
    }
    if (!peers.has(tunnel)) peers.set(tunnel, new Map());
    const configurationPeers = peers.get(tunnel)!;
    if (!configurationPeers.has(publicKey)) configurationPeers.set(publicKey, new Map());
    configurationPeers.get(publicKey)!.set(key, state);
    const name = deviceName(hass, state.entity_id);
    if (name && !names.has(publicKey)) names.set(publicKey, name);
  }

  const wanted = config.tunnels?.length ? new Set(config.tunnels) : undefined;
  const sort = config.sort ?? "status";
  const models: TunnelModel[] = [];

  for (const name of [...tunnels.keys()].sort()) {
    if (wanted && !wanted.has(name)) continue;
    const own = tunnels.get(name)!;
    const peerModels: PeerModel[] = [];

    for (const [publicKey, byKey] of peers.get(name) ?? []) {
      const access = byKey.get("access");
      const connected = byKey.get("connected");
      peerModels.push({
        id: publicKey,
        name: names.get(publicKey) ?? `${publicKey.slice(0, 8)}…`,
        connected: connected ? connected.state === "on" : undefined,
        restricted: access?.state === "off",
        handshake: stateText(byKey.get("latest_handshake")),
        received: stateNumber(byKey.get("data_received")),
        sent: stateNumber(byKey.get("data_sent")),
        endpoint: stateText(byKey.get("endpoint")),
        allowedIp: stateText(byKey.get("address")),
        connectedEntity: connected?.entity_id,
        accessEntity: access?.entity_id,
      });
    }

    const toggle = own.get("tunnel");
    models.push({
      name,
      enabled: toggle ? toggle.state === "on" : undefined,
      switchEntity: toggle?.entity_id,
      connectedPeers: stateNumber(own.get("connected_peers")),
      totalPeers: stateNumber(own.get("total_peers")),
      received: stateNumber(own.get("data_received")),
      sent: stateNumber(own.get("data_sent")),
      download: stateNumber(own.get("download_speed")),
      upload: stateNumber(own.get("upload_speed")),
      address: stateText(own.get("address")),
      listenPort: stateText(own.get("listen_port")),
      peers: sortPeers(peerModels, sort),
    });
  }

  const hubEntity = hub.values().next().value as HassEntity | undefined;
  const hubDevice = hubEntity ? deviceName(hass, hubEntity.entity_id) : undefined;

  return {
    server,
    name: config.title ?? hubDevice ?? "VPN",
    refreshEntity: hub.get("refresh")?.entity_id,
    available: states.some((state) => !UNKNOWN.has(state.state)),
    connectedPeers: stateNumber(hub.get("connected_peers")),
    totalPeers: stateNumber(hub.get("total_peers")),
    tunnels: models,
  };
}
