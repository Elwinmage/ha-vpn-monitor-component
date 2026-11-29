import { LitElement, html, type TemplateResult } from "lit";
import { property, state } from "lit/decorators.js";

import { localize, type StringKey } from "./localize";
import { resolveServer } from "./model";
import type { HomeAssistant, VpnMonitorCardConfig } from "./types";

// value sent in the config, label key in localize.ts
const SORTS: [string, StringKey][] = [
  ["status", "status"],
  ["name", "name"],
  ["traffic", "traffic"],
  ["handshake", "sort_handshake"],
];

export class VpnMonitorCardEditor extends LitElement {
  @property({ attribute: false }) public hass?: HomeAssistant;
  @state() private config?: VpnMonitorCardConfig;

  public setConfig(config: VpnMonitorCardConfig): void {
    this.config = config;
  }

  /** Tunnels of the selected dashboard, so the list is never guessed. */
  private tunnels(): string[] {
    if (!this.hass) return [];
    const server = resolveServer(this.hass, this.config);
    const names = new Set<string>();
    for (const [entityId, registry] of Object.entries(this.hass.entities)) {
      if (registry.platform !== "vpn_monitor") continue;
      const attributes = this.hass.states[entityId]?.attributes;
      if (!attributes?.tunnel) continue;
      if (server && attributes.server !== server) continue;
      names.add(attributes.tunnel as string);
    }
    return [...names].sort();
  }

  private schema() {
    const sorts = SORTS.map(([value, key]) => ({ value, label: localize(this.hass, key) }));
    const states = ["expanded", "collapsed"].map((value) => ({
      value,
      label: localize(this.hass, value as StringKey),
    }));
    const tunnels = this.tunnels().map((value) => ({ value, label: value }));
    return [
      { name: "device_id", selector: { device: { filter: [{ integration: "vpn_monitor" }] } } },
      { name: "title", selector: { text: {} } },
      { name: "tunnels", selector: { select: { multiple: true, mode: "list", options: tunnels } } },
      { name: "sort", selector: { select: { mode: "dropdown", options: sorts } } },
      { name: "default_state", selector: { select: { mode: "dropdown", options: states } } },
      { name: "show_restricted", selector: { boolean: {} } },
      { name: "show_details", selector: { boolean: {} } },
      { name: "show_controls", selector: { boolean: {} } },
    ];
  }

  private computeLabel = (field: { name: string }): string => {
    const labels: Record<string, StringKey> = {
      device_id: "server",
      title: "title",
      tunnels: "tunnels",
      sort: "sort",
      default_state: "default_state",
      show_restricted: "show_restricted",
      show_details: "show_details",
      show_controls: "show_controls",
    };
    return localize(this.hass, labels[field.name] ?? (field.name as StringKey));
  };

  private changed(event: CustomEvent): void {
    const config = { ...event.detail.value } as VpnMonitorCardConfig;
    for (const key of Object.keys(config) as (keyof VpnMonitorCardConfig)[]) {
      const value = config[key];
      if (value === "" || value === undefined || (Array.isArray(value) && !value.length)) {
        delete config[key];
      }
    }
    this.config = config;
    this.dispatchEvent(
      new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }),
    );
  }

  protected render(): TemplateResult {
    if (!this.hass || !this.config) return html``;
    return html`<ha-form
      .hass=${this.hass}
      .data=${{
        sort: "status",
        default_state: "expanded",
        show_restricted: false,
        show_details: true,
        show_controls: true,
        ...this.config,
      }}
      .schema=${this.schema()}
      .computeLabel=${this.computeLabel}
      @value-changed=${this.changed}
    ></ha-form>`;
  }
}

if (!customElements.get("vpn-monitor-card-editor")) {
  customElements.define("vpn-monitor-card-editor", VpnMonitorCardEditor);
}
