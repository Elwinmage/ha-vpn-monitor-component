// Minimal subset of the Home Assistant frontend types used by the card.

export interface HassEntity {
  entity_id: string;
  state: string;
  attributes: Record<string, any>;
  last_changed: string;
  last_updated: string;
}

export interface HassEntityRegistryDisplayEntry {
  entity_id: string;
  device_id?: string;
  platform?: string;
  entity_category?: string;
  hidden?: boolean;
}

export interface HassDevice {
  id: string;
  name: string | null;
  name_by_user: string | null;
}

export interface HomeAssistant {
  user?: { is_admin?: boolean };
  states: Record<string, HassEntity>;
  entities: Record<string, HassEntityRegistryDisplayEntry>;
  devices: Record<string, HassDevice>;
  language: string;
  locale?: { language: string };
  callService(domain: string, service: string, data?: Record<string, unknown>): Promise<unknown>;
}

export type PeerSort = "name" | "status" | "traffic" | "handshake";

export interface VpnMonitorCardConfig {
  type: string;
  // Config entry of the dashboard, taken from the "server" attribute of its entities
  server?: string;
  // Device of the dashboard, used by the visual editor to find the server
  device_id?: string;
  title?: string;
  // Tunnels to display; every polled interface when empty
  tunnels?: string[];
  sort?: PeerSort;
  // Peers blocked on the server; shown greyed out by default
  show_restricted?: boolean;
  // Per-peer public endpoint and allowed IPs
  show_details?: boolean;
  // State of the card when it loads
  default_state?: "expanded" | "collapsed";
  // Interface switch and per-peer access switch
  show_controls?: boolean;
}
