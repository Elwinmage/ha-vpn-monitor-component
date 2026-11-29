import { LitElement, css, html, nothing, type PropertyValues, type TemplateResult } from "lit";
import { property, state } from "lit/decorators.js";

import "./editor";
import { formatGiB, formatRate, localize, localizePeers, relativeTime } from "./localize";
import { buildModel, firstDevice, type TunnelModel, type PeerModel, type ServerModel } from "./model";
import type { HomeAssistant, VpnMonitorCardConfig } from "./types";

// Replaced at build time with the version of the integration manifest
declare const __VERSION__: string;

export class VpnMonitorCard extends LitElement {
  @property({ attribute: false }) public hass?: HomeAssistant;
  @state() private config?: VpnMonitorCardConfig;
  // Ephemeral: back to the configured default when the card is reloaded
  @state() private expanded = true;
  @state() private refreshing = false;

  public static getConfigElement(): HTMLElement {
    return document.createElement("vpn-monitor-card-editor");
  }

  public static getStubConfig(hass: HomeAssistant): Partial<VpnMonitorCardConfig> {
    return { device_id: firstDevice(hass) };
  }

  public setConfig(config: VpnMonitorCardConfig): void {
    if (!config) throw new Error("Invalid tunnel");
    this.config = { sort: "status", show_details: true, show_controls: true, ...config };
    this.expanded = (config.default_state ?? "expanded") === "expanded";
  }

  public getCardSize(): number {
    const model = this.model();
    if (!model) return 2;
    if (!this.expanded) return 1 + model.tunnels.length;
    return 1 + model.tunnels.reduce((total, item) => total + 1 + item.peers.length, 0);
  }

  public getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  protected shouldUpdate(changed: PropertyValues): boolean {
    if (changed.has("config") || changed.has("expanded") || changed.has("refreshing")) return true;
    const previous = changed.get("hass") as HomeAssistant | undefined;
    if (!previous || !this.hass) return true;
    // Re-render only when one of the dashboard entities changed
    const model = this.model();
    if (!model) return true;
    for (const [entityId, registry] of Object.entries(this.hass.entities)) {
      if (registry.platform !== "vpn_monitor") continue;
      if (this.hass.states[entityId]?.attributes?.server !== model.server) continue;
      if (previous.states[entityId] !== this.hass.states[entityId]) return true;
    }
    return false;
  }

  private model(): ServerModel | undefined {
    return this.hass && this.config ? buildModel(this.hass, this.config) : undefined;
  }

  private toggle(entityId: string | undefined, event: Event): void {
    event.stopPropagation();
    if (!entityId || !this.hass) return;
    const domain = entityId.split(".", 1)[0];
    this.hass.callService(domain, "toggle", { entity_id: entityId });
  }

  /** Press the refresh button of the integration, which polls the dashboard at once. */
  private async refresh(event: Event): Promise<void> {
    event.stopPropagation();
    const entityId = this.model()?.refreshEntity;
    if (!entityId || !this.hass || this.refreshing) return;
    this.refreshing = true;
    try {
      await this.hass.callService("button", "press", { entity_id: entityId });
    } finally {
      this.refreshing = false;
    }
  }

  private moreInfo(entityId: string | undefined): void {
    if (!entityId) return;
    this.dispatchEvent(
      new CustomEvent("hass-more-info", {
        detail: { entityId },
        bubbles: true,
        composed: true,
      }),
    );
  }

  private renderPeer(peer: PeerModel): TemplateResult {
    const status = peer.restricted ? "restricted" : peer.connected ? "on" : "off";
    const handshake = relativeTime(peer.handshake, this.hass);
    const detail = peer.restricted
      ? localize(this.hass, "restricted")
      : handshake
        ? localize(this.hass, "handshake", { time: handshake })
        : localize(this.hass, "never");

    return html`<div
      class="peer ${status}"
      @click=${() => this.moreInfo(peer.connectedEntity)}
      title=${peer.id}
    >
      <span class="dot ${status}"></span>
      <div class="peer-text">
        <span class="peer-name">${peer.name}</span>
        <span class="peer-detail">
          ${peer.allowedIp ? html`<span class="ip">${peer.allowedIp}</span>` : nothing} ${detail}
          ${this.config?.show_details && peer.endpoint
            ? html`<span class="endpoint">· ${peer.endpoint}</span>`
            : nothing}
        </span>
      </div>
      <span class="traffic">
        <span><ha-icon icon="mdi:arrow-down"></ha-icon>${formatGiB(peer.received, this.hass)}</span>
        <span><ha-icon icon="mdi:arrow-up"></ha-icon>${formatGiB(peer.sent, this.hass)}</span>
      </span>
      ${this.config?.show_controls && peer.accessEntity
        ? html`<ha-icon-button
            .path=${undefined}
            class="access"
            title=${localize(this.hass, peer.restricted ? "allow" : "restrict")}
            @click=${(event: Event) => this.toggle(peer.accessEntity, event)}
          >
            <ha-icon icon=${peer.restricted ? "mdi:account-lock" : "mdi:account-lock-open"}></ha-icon>
          </ha-icon-button>`
        : nothing}
    </div>`;
  }

  private renderInterface(item: TunnelModel): TemplateResult {
    const peers = this.config?.show_restricted
      ? item.peers
      : item.peers.filter((peer) => !peer.restricted);
    const hidden = item.peers.length - peers.length;
    const rate =
      item.download !== undefined || item.upload !== undefined
        ? html`<span class="rate">
            ${localize(this.hass, "download")} ${formatRate(item.download, this.hass)} ·
            ${localize(this.hass, "upload")} ${formatRate(item.upload, this.hass)}
          </span>`
        : nothing;

    return html`<div class="interface">
      <div class="interface-head ${item.enabled === false ? "down" : ""}">
        <ha-icon icon="mdi:vpn"></ha-icon>
        <div class="interface-text">
          <span class="interface-name">${item.name}</span>
          <span class="interface-detail">
            ${item.enabled === false
              ? localize(this.hass, "tunnel_down")
              : html`${item.address ?? ""}
                ${item.listenPort
                  ? html`· ${localize(this.hass, "port", { port: item.listenPort })}`
                  : nothing}`}
          </span>
        </div>
        <span class="counts">
          ${localizePeers(
            this.hass,
            item.connectedPeers ?? 0,
            item.totalPeers ?? item.peers.length,
          )}
        </span>
        ${this.config?.show_controls && item.switchEntity
          ? html`<ha-switch
              .checked=${item.enabled === true}
              title=${localize(this.hass, "toggle_tunnel")}
              @click=${(event: Event) => this.toggle(item.switchEntity, event)}
            ></ha-switch>`
          : nothing}
      </div>
      <div class="interface-totals">
        <span
          ><ha-icon icon="mdi:download"></ha-icon>${formatGiB(item.received, this.hass)}</span
        >
        <span><ha-icon icon="mdi:upload"></ha-icon>${formatGiB(item.sent, this.hass)}</span>
        ${rate}
      </div>
      ${this.expanded
        ? html`<div class="peers">
            ${peers.length
              ? peers.map((peer) => this.renderPeer(peer))
              : html`<div class="empty">${localize(this.hass, "no_peer")}</div>`}
            ${hidden > 0
              ? html`<div class="empty">
                  ${localize(this.hass, "hidden_restricted", { count: hidden })}
                </div>`
              : nothing}
          </div>`
        : nothing}
    </div>`;
  }

  protected render(): TemplateResult {
    if (!this.hass || !this.config) return html``;
    const model = this.model();
    if (!model) {
      return html`<ha-card><div class="empty pad">${localize(this.hass, "no_server")}</div></ha-card>`;
    }

    return html`<ha-card>
      <div class="header" @click=${() => (this.expanded = !this.expanded)}>
        <ha-icon icon="mdi:shield-lock-outline"></ha-icon>
        <div class="header-text">
          <span class="name">${model.name}</span>
          <span class="subtitle">
            ${model.available
              ? localizePeers(this.hass, model.connectedPeers ?? 0, model.totalPeers ?? 0)
              : localize(this.hass, "unavailable")}
          </span>
        </div>
        ${model.refreshEntity
          ? html`<ha-icon-button
              class="refresh${this.refreshing ? " spinning" : ""}"
              title=${localize(this.hass, "refresh")}
              @click=${(event: Event) => this.refresh(event)}
            >
              <ha-icon icon="mdi:refresh"></ha-icon>
            </ha-icon-button>`
          : nothing}
        <ha-icon class="chevron" icon=${this.expanded ? "mdi:chevron-up" : "mdi:chevron-down"}></ha-icon>
      </div>
      ${model.tunnels.length
        ? model.tunnels.map((item) => this.renderInterface(item))
        : html`<div class="empty pad">${localize(this.hass, "no_tunnel")}</div>`}
    </ha-card>`;
  }

  public static styles = css`
    ha-card {
      padding: 12px 0 8px;
      overflow: hidden;
    }
    .header,
    .interface-head,
    .peer {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 0 16px;
    }
    .header {
      cursor: pointer;
      padding-bottom: 8px;
    }
    .header > ha-icon {
      color: var(--state-icon-color, var(--primary-color));
      --mdc-icon-size: 28px;
    }
    .header-text,
    .interface-text,
    .peer-text {
      display: flex;
      flex-direction: column;
      min-width: 0;
      flex: 1;
    }
    .name {
      font-size: 1.1rem;
      font-weight: 500;
    }
    .subtitle,
    .interface-detail,
    .peer-detail {
      font-size: 0.8rem;
      color: var(--secondary-text-color);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .chevron {
      color: var(--secondary-text-color);
    }
    .refresh {
      --mdc-icon-button-size: 36px;
      --mdc-icon-size: 20px;
      color: var(--secondary-text-color);
    }
    .refresh.spinning ha-icon {
      animation: wgd-spin 1s linear infinite;
    }
    @keyframes wgd-spin {
      to {
        transform: rotate(360deg);
      }
    }
    @media (prefers-reduced-motion: reduce) {
      .refresh.spinning ha-icon {
        animation: none;
        opacity: 0.5;
      }
    }
    .interface {
      border-top: 1px solid var(--divider-color);
      padding-top: 8px;
      margin-top: 4px;
    }
    .interface-head.down ha-icon,
    .interface-head.down .interface-name {
      color: var(--secondary-text-color);
    }
    .interface-name {
      font-weight: 500;
    }
    .counts {
      font-size: 0.8rem;
      color: var(--secondary-text-color);
      white-space: nowrap;
    }
    .interface-totals {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      padding: 2px 16px 6px 46px;
      font-size: 0.8rem;
      color: var(--secondary-text-color);
    }
    .interface-totals ha-icon,
    .traffic ha-icon {
      --mdc-icon-size: 14px;
      margin-right: 2px;
      vertical-align: -2px;
    }
    .peer {
      padding: 4px 16px;
      cursor: pointer;
      border-radius: 8px;
    }
    .peer:hover {
      background: var(--secondary-background-color);
    }
    .peer.restricted .peer-name {
      text-decoration: line-through;
      color: var(--secondary-text-color);
    }
    .peer-name {
      font-size: 0.95rem;
    }
    .ip {
      font-family: var(--code-font-family, monospace);
      margin-right: 6px;
    }
    .endpoint {
      opacity: 0.8;
    }
    .dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      flex: 0 0 auto;
      margin-left: 9px;
      background: var(--disabled-text-color);
    }
    .dot.on {
      background: var(--success-color, #43a047);
      box-shadow: 0 0 6px var(--success-color, #43a047);
    }
    .dot.restricted {
      background: var(--error-color, #e53935);
    }
    .traffic {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      font-size: 0.75rem;
      color: var(--secondary-text-color);
      white-space: nowrap;
    }
    .access {
      --mdc-icon-button-size: 32px;
      --mdc-icon-size: 20px;
      color: var(--secondary-text-color);
    }
    .empty {
      font-size: 0.85rem;
      color: var(--secondary-text-color);
      padding: 4px 16px 4px 46px;
    }
    .empty.pad {
      padding: 8px 16px;
    }
    .rate {
      margin-left: auto;
    }
  `;
}

if (!customElements.get("vpn-monitor-card")) {
  customElements.define("vpn-monitor-card", VpnMonitorCard);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  ((window as any).customCards = (window as any).customCards || []).push({
    type: "vpn-monitor-card",
    name: "VPN",
    description: "WireGuard and OpenVPN tunnels and peers",
    preview: true,
    documentationURL: "https://github.com/Elwinmage/ha-vpn-monitor-component",
  });
  console.info(`%c vpn-monitor-card %c ${__VERSION__} `, "background:#555;color:#fff", "background:#1e88e5;color:#fff");
}
