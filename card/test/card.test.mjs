// Loads the built card in a DOM and checks that it registers and renders.
//
// This is a smoke test, not a unit test suite: it catches a bundle that no
// longer runs (a compiler or plugin change) and obvious rendering mistakes.

import assert from "node:assert/strict";
import test from "node:test";

import { JSDOM } from "jsdom";

const dom = new JSDOM("<!doctype html><html><body></body></html>", { pretendToBeVisual: true });
for (const key of Object.getOwnPropertyNames(dom.window)) {
  if (key in globalThis) continue;
  try {
    globalThis[key] = dom.window[key];
  } catch {
    /* read-only global, ignore */
  }
}
for (const key of ["window", "document", "navigator", "customElements", "HTMLElement"]) {
  Object.defineProperty(globalThis, key, { value: dom.window[key], configurable: true });
}

await import("../../custom_components/vpn_monitor/frontend/vpn-monitor-card.js");

const SERVER = "entry1";
const ROWS = [
  ["sensor.hub_cp", "1", { key: "connected_peers" }, "dev_hub"],
  ["sensor.hub_tp", "3", { key: "total_peers" }, "dev_hub"],
  ["button.hub_refresh", "unknown", { key: "refresh" }, "dev_hub"],
  ["switch.wg0", "on", { key: "tunnel", tunnel: "wg0" }, "dev_wg0"],
  ["sensor.wg0_cp", "1", { key: "connected_peers", tunnel: "wg0" }, "dev_wg0"],
  ["sensor.wg0_tp", "2", { key: "total_peers", tunnel: "wg0" }, "dev_wg0"],
  ["sensor.wg0_rx", "2.0", { key: "data_received", tunnel: "wg0" }, "dev_wg0"],
  ["sensor.wg0_tx", "1.5", { key: "data_sent", tunnel: "wg0" }, "dev_wg0"],
  ["sensor.wg0_addr", "10.0.0.1/24", { key: "address", tunnel: "wg0" }, "dev_wg0"],
  ["binary_sensor.phone", "on", { key: "connected", tunnel: "wg0", peer: "PK1" }, "dev_phone"],
  ["sensor.phone_hs", new Date(Date.now() - 42_000).toISOString(),
   { key: "latest_handshake", tunnel: "wg0", peer: "PK1" }, "dev_phone"],
  ["sensor.phone_rx", "1.25", { key: "data_received", tunnel: "wg0", peer: "PK1" }, "dev_phone"],
  ["sensor.phone_ip", "10.0.0.2/32", { key: "address", tunnel: "wg0", peer: "PK1" }, "dev_phone"],
  ["switch.phone_access", "on", { key: "access", tunnel: "wg0", peer: "PK1" }, "dev_phone"],
  ["binary_sensor.old", "off", { key: "connected", tunnel: "wg0", peer: "PK2" }, "dev_old"],
  ["switch.old_access", "off", { key: "access", tunnel: "wg0", peer: "PK2" }, "dev_old"],
];

const serviceCalls = [];

function fakeHass(language = "en", overrides = {}) {
  const rows = ROWS.map(([id, state, attrs, device]) => ({
    id,
    state: overrides[id] ?? state,
    attrs: { ...attrs, server: SERVER },
    device,
  }));
  return {
    language,
    locale: { language },
    states: Object.fromEntries(
      rows.map((r) => [r.id, { entity_id: r.id, state: r.state, attributes: r.attrs }]),
    ),
    entities: Object.fromEntries(
      rows.map((r) => [r.id, { entity_id: r.id, platform: "vpn_monitor", device_id: r.device }]),
    ),
    devices: {
      dev_hub: { id: "dev_hub", name: "VPN test", name_by_user: null },
      dev_wg0: { id: "dev_wg0", name: "wg0", name_by_user: null },
      dev_phone: { id: "dev_phone", name: "phone", name_by_user: null },
      dev_old: { id: "dev_old", name: "old-tablet", name_by_user: null },
    },
    callService: async (domain, service, data) => {
      serviceCalls.push([domain, service, data]);
    },
  };
}

async function render(config = {}, language = "en", overrides = {}) {
  const card = document.createElement("vpn-monitor-card");
  card.setConfig({ type: "custom:vpn-monitor-card", ...config });
  card.hass = fakeHass(language, overrides);
  document.body.append(card);
  await card.updateComplete;
  return { card, text: card.shadowRoot.textContent.replace(/\s+/g, " ").trim() };
}

test("the bundle registers the card and its editor", () => {
  const card = customElements.get("vpn-monitor-card");
  assert.ok(card, "vpn-monitor-card is not registered");
  assert.ok(customElements.get("vpn-monitor-card-editor"), "editor is not registered");
  // The reactive properties come from the decorators: a compiler change can drop them
  assert.deepEqual(
    [...card.elementProperties.keys()].sort(),
    ["config", "expanded", "hass", "refreshing"],
  );
  assert.ok(card.styles, "the card has no styles");
  assert.equal(window.customCards[0].type, "vpn-monitor-card");
});

test("an empty configuration is refused", () => {
  const card = document.createElement("vpn-monitor-card");
  assert.throws(() => card.setConfig(undefined));
});

test("the card renders the dashboard, its interface and its peers", async () => {
  const { card, text } = await render({ show_restricted: true });
  assert.match(text, /VPN test/);
  assert.match(text, /wg0/);
  assert.match(text, /10\.0\.0\.1\/24/);
  assert.match(text, /phone/);
  assert.match(text, /10\.0\.0\.2\/32/);
  assert.match(text, /42 seconds ago/);
  assert.match(text, /old-tablet/);
  assert.match(text, /Restricted/);
  assert.ok(card.getCardSize() > 1);
});

test("restricted peers are hidden unless asked for", async () => {
  const { text } = await render();
  assert.doesNotMatch(text, /old-tablet/);
  assert.match(text, /restricted peer/);
});

test("the peer count agrees in number, in every language", async () => {
  const plural = await render({}, "fr");
  assert.match(plural.text, /1 pairs sur 3/);
  const singular = await render({}, "fr", { "sensor.hub_tp": "1", "sensor.wg0_tp": "1" });
  assert.match(singular.text, /1 pair sur 1/);
  assert.doesNotMatch(singular.text, /1 pairs sur 1/);
});

test("a collapsed card hides the peers", async () => {
  const { text } = await render({ default_state: "collapsed" });
  assert.doesNotMatch(text, /10\.0\.0\.2\/32/);
  assert.match(text, /wg0/);
});


test("the refresh control presses the button of the integration", async () => {
  serviceCalls.length = 0;
  const { card } = await render();
  const button = card.shadowRoot.querySelector("ha-icon-button.refresh");
  assert.ok(button, "no refresh control in the header");

  // A click must refresh without folding the card open or shut
  const before = card.expanded;
  button.dispatchEvent(new window.MouseEvent("click", { bubbles: true, composed: true }));
  await card.updateComplete;
  assert.deepEqual(serviceCalls, [["button", "press", { entity_id: "button.hub_refresh" }]]);
  assert.equal(card.expanded, before);
});

test("without the refresh entity the control is absent", async () => {
  const card = document.createElement("vpn-monitor-card");
  card.setConfig({ type: "custom:vpn-monitor-card" });
  const hass = fakeHass();
  delete hass.states["button.hub_refresh"];
  delete hass.entities["button.hub_refresh"];
  card.hass = hass;
  document.body.append(card);
  await card.updateComplete;
  assert.equal(card.shadowRoot.querySelector("ha-icon-button.refresh"), null);
});
