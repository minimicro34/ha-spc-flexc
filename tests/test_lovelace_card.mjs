import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { Script, runInNewContext } from "node:vm";
import test from "node:test";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");
const packageInfo = JSON.parse(read("../frontend/package.json"));
const frontend = read("../custom_components/spc_flexc/www/ha-spc-flexc-card.js");
const source = read("../frontend/src/ha-spc-flexc-card.js");
const registration = read("../custom_components/spc_flexc/frontend.py");

test("bundled Lovelace card is valid JavaScript", () => {
  assert.doesNotThrow(() => new Script(frontend));
});

test("bundled card version matches frontend package", () => {
  assert.match(frontend, new RegExp('^const CARD_VERSION = "' + packageInfo.version.replaceAll(".", "\\.") + '";'));
});

test("bundled card exposes its custom element", () => {
  assert.match(frontend, /customElements\.define\(/);
  assert.match(frontend, /spc-flexc-card/);
});

test("bundled card preserves panel-specific registry scoping", () => {
  assert.match(source, /_scopedStates\(includeIntegration = false\)/);
  assert.match(source, /_scopeEntityIds\(/);
});

test("bundled card includes existing communication and X-BUS diagnostics", () => {
  assert.match(frontend, /_renderFlexcCommunication/);
  assert.match(frontend, /_getXBusDevices/);
});

test("bundled resource is registered from the integration", () => {
  assert.match(registration, /\/spc_flexc\/ha-spc-flexc-card\.js/);
  assert.match(registration, /www" \/ "ha-spc-flexc-card\.js"/);
});

test("bundled card does not depend on standalone HACS resource", () => {
  assert.match(registration, /_LEGACY_PATHS/);
  assert.match(registration, /Migrated standalone SPC FlexC Card Lovelace resource/);
});

function cardClass(overrides = {}) {
  const registered = new Map();
  class MockElement {
    constructor() { this.innerHTML = ""; this.style = { minHeight: "" }; }
    getBoundingClientRect() { return { height: 0 }; }
    querySelector() { return null; }
    querySelectorAll() { return []; }
    addEventListener() {}
    removeEventListener() {}
  }
  const document = {
    createElement(tag) {
      if (tag === "template") {
        return {
          set innerHTML(html) {
            this.content = { querySelector: () => ({
              innerHTML: html,
              querySelector: () => null,
              querySelectorAll: () => [],
            }) };
          },
        };
      }
      return new MockElement();
    },
  };
  const context = {
    HTMLElement: MockElement,
    customElements: {
      define(name, klass) { registered.set(name, klass); },
      get(name) { return registered.get(name); },
    },
    document,
    navigator: { language: "en" },
    window: { customCards: [], setTimeout(callback) { callback(); return 0; }, clearTimeout() {} },
    console,
    Intl,
    Date,
    Map,
    Set,
    Promise,
    setTimeout() { return 0; },
    clearTimeout() {},
    ...overrides,
  };
  runInNewContext(frontend, context);
  const Card = registered.get("spc-flexc-card");
  assert.ok(Card, "bundled card must register its custom element");
  Card.testRender = runInNewContext("spcFlexCImmediateRender", context);
  return Card;
}

test("card selects a system alarm entity for its default config", () => {
  const Card = cardClass();
  const config = Card.getStubConfig({ states: {
    "alarm_control_panel.garage": { attributes: {} },
    "alarm_control_panel.spc": { attributes: { areas: { 1: {} } } },
  } });
  assert.equal(config.entity, "alarm_control_panel.spc");
});

test("card rejects configuration without an alarm entity", () => {
  const Card = cardClass();
  const card = new Card();
  assert.throws(() => card.setConfig({}), /requires an alarm_control_panel entity/);
});

test("card escapes untrusted text before HTML rendering", () => {
  const Card = cardClass();
  const card = new Card();
  assert.equal(card._escapeHtml('<script a="x">&</script>'), "&lt;script a=&quot;x&quot;&gt;&amp;&lt;/script&gt;");
});

test("card treats missing alarm entity as an error rather than arming another panel", () => {
  const Card = cardClass();
  const card = new Card();
  card._config = { entity: "alarm_control_panel.missing" };
  card._hass = { states: {}, locale: { language: "en" } };
  card._t = (key) => key;
  card._render();
  assert.match(card.innerHTML, /card\.entity_not_found/);
});

test("card state labels distinguish triggered and disarmed", () => {
  const Card = cardClass();
  const card = new Card();
  card._t = (key) => key;
  assert.equal(card._stateLabel("triggered"), "state.alarm");
  assert.equal(card._stateLabel("disarmed"), "state.disarmed");
  assert.equal(card._stateClass("triggered"), "danger");
  assert.equal(card._stateClass("disarmed"), "ok");
});

test("card does not show empty technical diagnostic fields", () => {
  const Card = cardClass();
  const card = new Card();
  assert.equal(card._technicalLine("Battery", null), "");
  assert.equal(card._technicalLine("Battery", "  "), "");
  assert.match(card._technicalLine("Battery", "<5"), /&lt;5/);
});

test("system diagnostics never include faults from a different panel", () => {
  const Card = cardClass();
  const card = new Card();
  card._hass = { states: {
    "binary_sensor.panel_fault": { state: "on", attributes: { device_class: "problem", friendly_name: "Panel fault" } },
    "binary_sensor.other_fault": { state: "on", attributes: { device_class: "problem", friendly_name: "Other fault" } },
  }, locale: { language: "en" } };
  card._diagnosticScope = {
    entityIds: new Set(["binary_sensor.panel_fault"]),
    entryMap: new Map(),
  };
  const diagnostics = card._getSystemDiagnostics();
  assert.equal(diagnostics.scopeAvailable, true);
  assert.equal(diagnostics.faults.length, 1);
  assert.equal(diagnostics.faults[0].entityId, "binary_sensor.panel_fault");
});

test("missing registry scope is not interpreted as a healthy system", () => {
  const Card = cardClass();
  const card = new Card();
  card._hass = { states: {}, locale: { language: "en" } };
  const diagnostics = card._getSystemDiagnostics();
  assert.equal(diagnostics.scopeAvailable, false);
  assert.equal(diagnostics.connection, null);
  assert.equal(diagnostics.engineerMode, null);
  assert.equal(diagnostics.faults.length, 0);
});

test("technical diagnostic lines escape both labels and values", () => {
  const Card = cardClass();
  const card = new Card();
  const html = card._technicalLine("<Panel>", '"><img>');
  assert.match(html, /&lt;Panel&gt;/);
  assert.match(html, /&quot;&gt;&lt;img&gt;/);
  assert.doesNotMatch(html, /<img>/);
});

test("modem diagnostics use panel-scoped identities and translated fault states", () => {
  const Card = cardClass();
  const card = new Card();
  card._hass = { locale: { language: "fr" } };
  card._diagnosticScope = { selected: { config_entry_id: "entry" } };
  const make = (key, state, panel = "entry") => ({
    entityId: `binary_sensor.${panel}_${key}`,
    stateObj: { state, attributes: { friendly_name: "UNRELATED INSTALLATION NAME" } },
    registryEntry: { config_entry_id: panel, unique_id: `${panel}_${key}` },
  });
  const modem2 = make("modem_2_fault", "unknown");
  const line2 = make("modem_2_line_fault", "unavailable");
  const modem1 = make("modem_1_fault", "on");
  card._scopedStates = () => [
    make("modem_1_fault", "off", "other"),
    modem1, make("modem_1_line_fault", "off"), modem2, line2,
  ];
  let html = card._renderModemDiagnostics();
  assert.match(html, /data-system-detail-key="modems"/);
  assert.match(html, /Défaut modem 1/);
  assert.match(html, /Défaut ligne modem 2/);
  assert.match(html, /Inconnu/);
  assert.match(html, /Indisponible/);
  assert.match(html, /1 Défaut/);
  assert.doesNotMatch(html, /UNRELATED INSTALLATION NAME/);
  modem1.stateObj.state = "off";
  html = card._renderModemDiagnostics();
  assert.match(html, /État non déterminé/);
  modem2.stateObj.state = "off";
  line2.stateObj.state = "off";
  html = card._renderModemDiagnostics();
  assert.match(html, /<summary class="ok">Aucun défaut actif/);
  card._diagnosticScope.selected.config_entry_id = "missing";
  assert.equal(card._renderModemDiagnostics(), "");
});

test("unknown alarm states never receive the armed or disarmed styling", () => {
  const Card = cardClass();
  const card = new Card();
  assert.equal(card._stateClass("unknown"), "muted");
  assert.equal(card._stateClass("unavailable"), "muted");
  assert.equal(card._stateClass("triggered"), "danger");
});

test("release metadata keeps bundled card and integration versions synchronized", () => {
  const manifest = JSON.parse(read("../custom_components/spc_flexc/manifest.json"));
  const lock = JSON.parse(read("../frontend/package-lock.json"));
  assert.match(manifest.version, /^[0-9]+[.][0-9]+[.][0-9]+(?:-beta[.][0-9]+)?$/);
  assert.equal(lock.version, packageInfo.version);
  assert.equal(lock.packages[""].version, packageInfo.version);
  assert.match(registration, /_CARD_VERSION = _bundled_card_version\(\)/);
  assert.match(registration, /_CARD_FILE\.open\(encoding="utf-8"\)/);
});

test("recent FlexC events render reception time and discovered area/zone names", () => {
  assert.match(frontend, /event\.received_at \? this\._formatEventDateTime\(event\.received_at\)/);
  assert.match(frontend, /_formatEventDateTime\(value\)/);
  assert.match(frontend, /timeStyle: "medium"/);
  assert.match(frontend, /class="technical-line event-history-row"/);
  assert.match(frontend, /\.event-history-row \{/);
  assert.match(frontend, /event\.area_name \? ` — \$\{event\.area_name\}`/);
  assert.match(frontend, /event\.zone_name \? ` — \$\{event\.zone_name\}`/);
  assert.match(frontend, /this\._escapeHtml\(String\(metadata\)\)/);
});

test("disabled event sensor has a localized activation hint", () => {
  const translations = read("../frontend/src/spc-flexc-i18n.js");
  assert.match(frontend, /eventSensor && eventSensor\.stateObj\.state !== "unavailable"/);
  assert.match(frontend, /this\._t\("system\.event_enable_hint"\)/);
  assert.match(translations, /"system\.event_enable_hint": "Pour afficher/);
  assert.match(translations, /"system\.event_enable_hint": "To display/);
});


test("panel status snapshot distinguishes flags and escapes Ethernet data", () => {
  const Card = cardClass();
  const card = new Card();
  card._t = (key) => key;
  card._scopedStates = () => [{
    entityId: "sensor.panel_status_diagnostics",
    stateObj: {
      state: "2026-11-26T20:00:00+00:00",
      attributes: {
        system_alerts: { network_fault: { active: false, alerted: true, isolated: true } },
        ethernet: { IP_ADDRESS: "<img>", DHCP_ENABLED: "1" },
      },
    },
  }];
  const html = card._renderPanelStatus();
  assert.match(html, /panel_status\.alerted/);
  assert.match(html, /panel_status\.isolated/);
  assert.doesNotMatch(html, /panel_status\.active/);
  assert.match(html, /&lt;img&gt;/);
  assert.doesNotMatch(html, /<img>/);
});

test("unknown panel snapshot does not display stale flags", () => {
  const Card = cardClass();
  const card = new Card();
  card._t = (key) => key;
  card._scopedStates = () => [{
    entityId: "sensor.panel_status_diagnostics",
    stateObj: { state: "unknown", attributes: {
      system_alerts: { network_fault: { active: true } }, ethernet: {},
    } },
  }];
  assert.match(card._renderPanelStatus(), /panel_status\.unknown/);
  assert.doesNotMatch(card._renderPanelStatus(), /panel_status\.network_fault/);
});

test("panel status rows have scoped alignment and wrapping styles", () => {
  assert.match(frontend, /\[data-technical-section="panel-status"\] \.technical-line \{\s*display: grid;/);
  assert.match(frontend, /grid-template-columns: minmax\(0, 1fr\) minmax\(0, 1fr\)/);
  assert.match(frontend, /\[data-technical-section="panel-status"\] \.technical-line > span:last-child \{\s*text-align: right;/);
});

test("system health prefers known live panel faults over the snapshot", () => {
  const card = new (cardClass())();
  card._t = (key) => key;
  card._locale = () => "en";
  card._diagnosticScope = { entityIds: new Set(), selected: { config_entry_id: "entry" } };
  const snapshot = { entityId: "sensor.panel_status", stateObj: { state: "2026-11-26T20:00:00+00:00", attributes: { ethernet: {}, system_alerts: { mains_fault: { active: true }, network_fault: { active: true }, rf_jamming: { active: true }, battery_fault: { alerted: true }, cabinet_tamper: { isolated: true } } } } };
  const fault = (key, state, name, panel = "entry") => ({
    entityId: "binary_sensor." + key,
    registryEntry: { config_entry_id: panel, unique_id: panel + "_" + key },
    stateObj: { state, attributes: { device_class: "problem", friendly_name: name } }
  });
  const mains = fault("mains_fault", "on", "Mains");
  const xbus = fault("xbus_mains_fault", "off", "X-BUS mains");
  const rf = fault("rf_jamming", "on", "RF event");
  let scoped = [snapshot, mains, xbus, rf];
  card._scopedStates = () => scoped;
  const labels = () => Array.from(card._getSystemDiagnostics().faults, f => f.friendlyName).sort();
  assert.deepEqual(labels(), ["Mains", "RF event", "panel_status.network_fault", "panel_status.rf_jamming"]);

  // Live restore clears the overview while the technical snapshot stays active.
  mains.stateObj.state = "off";
  assert.deepEqual(labels(), ["RF event", "panel_status.network_fault", "panel_status.rf_jamming"]);
  assert.equal(snapshot.stateObj.attributes.system_alerts.mains_fault.active, true);
  for (const state of ["unknown", "unavailable"]) {
    mains.stateObj.state = state;
    assert.ok(labels().includes("panel_status.mains_fault"), state);
  }
  // An unrelated X-BUS fault or a different panel must not mask fallback.
  scoped = [snapshot, xbus, rf];
  assert.ok(labels().includes("panel_status.mains_fault"));
  scoped.push(fault("mains_fault", "off", "Other mains", "other-entry"));
  assert.ok(labels().includes("panel_status.mains_fault"));
  for (const [key, entityKey] of [
    ["battery_fault", "battery_fault"],
    ["cabinet_tamper", "panel_tamper"],
    ["psu_fault", "psu_fault"],
    ["aux_fuse_fault", "aux_fuse_fault"],
    ["external_bell_fuse_fault", "external_bell_fuse_fault"],
    ["internal_bell_fuse_fault", "internal_bell_fuse_fault"],
    ["bell_tamper", "bell_tamper"],
    ["aux_tamper_1", "aux_tamper_1"],
    ["aux_tamper_2", "aux_tamper_2"],
    ["antenna_tamper", "antenna_tamper"],
    ["rf_jamming", "panel_rf_jamming"],
    ["xbus_cable_fault", "xbus_cable_fault"],
  ]) {
    snapshot.stateObj.attributes.system_alerts[key] = { active: true };
    const live = fault(entityKey, "off", key);
    scoped.push(live);
    assert.ok(!labels().includes("panel_status." + key), key);
    live.stateObj.state = "on";
    assert.ok(labels().includes(key), key);
    assert.ok(!labels().includes("panel_status." + key), key);
    live.stateObj.state = "unavailable";
    assert.ok(labels().includes("panel_status." + key), key);
    if (key === "rf_jamming") assert.ok(labels().includes("RF event"));
  }
  snapshot.stateObj.state = "unknown";
  assert.deepEqual(labels(), ["RF event"]);
});

function journalCard(Card = cardClass()) {
  const card = new Card();
  card._config = { entity: "alarm_control_panel.spc" };
  card._hass = { user: { id: "admin", is_admin: true }, locale: { language: "fr" }, config: { time_zone: "Europe/Paris" } };
  card._diagnosticScopeForEntity = card._config.entity;
  card._diagnosticScope = { selected: { config_entry_id: "panel-one" } };
  card._panelEntityIds = () => new Set([card._config.entity]);
  card._getZones = () => [{ zoneId: 7, areaId: 1, name: "TV" }];
  card._getAreas = () => [{ id: 1, numericId: 1, name: "Logis" }];
  card._getDoors = () => [];
  card._getFlexcCommunication = () => [{ id: 2, name: "HA", atps: [{ id: 3, displayId: 1, sequenceId: 1, name: "Ethernet" }] }];
  card._getMappingGates = () => [];
  card._locale = () => "fr-FR";
  card._render = () => {};
  return card;
}

test("journal tab is administrator-only and requires a resolved panel", () => {
  const card = journalCard();
  assert.match(card._renderTabs(), /data-tab="logs"/);
  assert.equal(card._logScope(), "panel-one");
  card._hass.user.is_admin = false;
  assert.doesNotMatch(card._renderTabs(), /data-tab="logs"/);
  assert.equal(card._logs(), null);
  card._hass.user.is_admin = true;
  card._diagnosticScopeForEntity = "alarm_control_panel.other";
  assert.equal(card._logScope(), null);
});

test("journal rendering and selection do not read automatically", () => {
  const card = journalCard();
  let calls = 0;
  card._hass.callWS = () => { calls++; };
  assert.match(card._renderLogs(), /Lire le journal/);
  const state = card._logs();
  state.kind = "access";
  assert.match(card._renderLogs(), /Aucun équipement/);
  state.kind = "atp";
  card._renderLogs();
  assert.equal(state.id, 2);
  assert.equal(state.atp, 1);
  assert.equal(calls, 0);
});

test("manual journal reads are scoped, single-flight and cached by selection", async () => {
  const card = journalCard();
  const state = card._logs();
  state.kind = "atp_network";
  let request, resolve, calls = 0;
  card._hass.callWS = (data) => {
    request = data; calls++;
    return new Promise((done) => { resolve = done; });
  };
  const pending = card._readPanelLog();
  await card._readPanelLog();
  assert.equal(calls, 1);
  assert.equal(request.type, "call_service");
  assert.equal(request.return_response, true);
  assert.equal(request.service_data.config_entry_id, "panel-one");
  assert.equal(request.service_data.id, 2);
  assert.equal(request.service_data.atp, 1);
  const key = card._logSelection(state).key;
  state.kind = "system";
  resolve({ response: { log: "atp_network", count: 1, total: 1, entries: [{ text: "OK", message_id: 2 }] } });
  await pending;
  assert.equal(state.cache.get(key).response.entries[0].text, "OK");
  assert.equal(state.cache.has(card._logSelection(state).key), false);
  assert.equal(state.pending, null);
});

test("zone journal formats resistance, seconds and escapes panel text", async () => {
  const card = journalCard();
  const state = card._logs();
  state.kind = "zone";
  card._hass.callWS = async () => ({ response: { log: "zone", count: 2, total: 250, entries: [
    { time: "2026-11-30T13:06:38+01:00", input: 0, resistance: 46, zone_id: 7 },
    { time: null, input: 1, resistance: 93, text: "<img>" },
  ] } });
  await card._readPanelLog();
  const html = card._renderLogs();
  assert.match(html, /4,6 kΩ/);
  assert.match(html, /9,3 kΩ/);
  assert.match(html, /13:06:38/);
  assert.match(html, /&lt;img&gt;/);
  assert.doesNotMatch(html, /<img>/);
  assert.match(html, /2 entrées sur 250/);
  state.limit = 10;
  assert.doesNotMatch(card._renderLogs(), /4,6 kΩ/);
});

test("journal response is discarded after user changes", async () => {
  const card = journalCard();
  let resolve;
  card._hass.callWS = () => new Promise((done) => { resolve = done; });
  const old = card._logs();
  const pending = card._readPanelLog();
  card._hass.user = { id: "another-admin", is_admin: true };
  const next = card._logs();
  resolve({ response: { log: "system", total: 1, entries: [{ text: "private" }] } });
  await pending;
  assert.equal(old.cache.size, 0);
  assert.equal(next.cache.size, 0);
});

test("journal cache and pending read survive card recreation without rereading", async () => {
  const Card = cardClass();
  const first = journalCard(Card);
  let resolve, calls = 0;
  first._hass.callWS = () => { calls++; return new Promise(done => { resolve = done; }); };
  const old = first._logs();
  const pending = first._readPanelLog();
  first._resetLogs();
  first.isConnected = false;
  const second = journalCard(Card);
  assert.equal(second._logs(), old);
  assert.ok(second._logs().pending);
  await second._readPanelLog();
  assert.equal(calls, 1);
  resolve({ response: { log: "system", total: 1, entries: [{ time: "2026-11-30T13:06:38+01:00", text: "OK" }] } });
  await pending;
  assert.match(second._renderLogs(), /OK/);
  assert.match(second._renderLogs(), /Durée/);
  assert.doesNotMatch(second._renderLogs(), /data-spc-log-row/);
  assert.equal(second._logs().pending, null);
  const other = journalCard(Card);
  other._diagnosticScope.selected.config_entry_id = "panel-two";
  assert.equal(other._logs().cache.size, 0);
  assert.equal(second._logs().cache.size, 1);
  second._hass.user = { id: "admin", is_admin: false };
  assert.equal(second._logs(), null);
  assert.equal(old.cache.size, 0);
});

test("zone details retain raw resistance but omit redundant time", async () => {
  const card = journalCard();
  const state = card._logs();
  state.kind = "zone";
  card._hass.callWS = async () => ({ response: { log: "zone", total: 1, entries: [{ time: "2026-11-30T13:06:38+01:00", input: 1, resistance: 93 }] } });
  await card._readPanelLog();
  state.expanded.add(0);
  const html = card._renderLogs();
  assert.match(html, /<dt>resistance<\/dt><dd>93<\/dd>/);
  assert.doesNotMatch(html, /<dt>time<\/dt>/);
  assert.match(html, /spc-log-primary/);
});

test("journal elapsed timer uses the original start and does not restart on rerender", () => {
  let intervalCalls = 0, cleared = 0, tick, now = 10000;
  class Clock extends Date { static now() { return now; } }
  const Card = cardClass({ Date: Clock, window: {
    customCards: [], setInterval(fn) { tick = fn; return ++intervalCalls; },
    clearInterval() { cleared++; },
  } });
  const card = journalCard(Card);
  const state = card._logs();
  state.pending = { started: 10000 };
  const elapsed = { textContent: "" };
  card.querySelector = selector => selector === "[data-spc-log-elapsed]" ? elapsed : null;
  card._syncLogTimer();
  now = 13700;
  tick();
  assert.equal(elapsed.textContent, "3 s");
  card._syncLogTimer();
  assert.equal(intervalCalls, 1);
  now = 20000;
  tick();
  assert.equal(elapsed.textContent, "10 s");
  state.pending = null;
  card._syncLogTimer();
  assert.equal(cleared, 1);
});

test("unchanged journal DOM stays connected while ordinary views still replace content", () => {
  let nextCard, current, replacements = 0;
  const makeCard = (tab, markup, bannerText) => {
    const active = { dataset: { tab }, addEventListener() {} };
    const tabs = { replaceWith(node) { current.tabs = node; } };
    const content = {
      innerHTML: markup,
      replaceWith(node) { replacements++; current.content = node; },
      before(node) { current.banner = node; },
    };
    const banner = { textContent: bannerText, replaceWith(node) { current.banner = node; }, remove() { current.banner = null; } };
    const title = { textContent: "Panel" };
    return {
      content, banner, tabs, active,
      querySelector(selector) {
        return { ".content": this.content, ".tabs": this.tabs, ".spc-intrusion-banner": this.banner, ".title": title, "[data-tab].active": this.active }[selector] || null;
      },
      querySelectorAll(selector) { return selector === "[data-tab]" ? [this.active] : []; },
    };
  };
  const Card = cardClass({ document: {
    createElement() { return { set innerHTML(html) {}, content: { querySelector() { return nextCard; } } }; },
  } });
  const card = journalCard(Card);
  card._getAlarmEntity = () => ({ attributes: {} });
  card._styles = () => "";
  card._renderTabs = () => "";
  card._renderIntrusionBanner = () => "";
  card._renderActiveView = () => "";
  card._updateZoneOperatingSummaries = () => {};
  card.querySelector = selector => selector === ":scope > ha-card" ? current : null;
  card.replaceChildren = node => { current = node; };
  card._logs();
  card._activeTab = "logs";
  nextCard = makeCard("logs", "<select>stable</select>", "clear");
  Card.testRender.call(card);
  const original = current.content;
  nextCard = makeCard("logs", "<select>stable</select>", "alarm");
  Card.testRender.call(card);
  assert.equal(current.content, original);
  assert.equal(current.banner.textContent, "alarm");
  assert.equal(replacements, 0);
  nextCard = makeCard("logs", "<select>changed</select>", "alarm");
  Card.testRender.call(card);
  assert.equal(replacements, 1);
  assert.notEqual(current.content, original);
  card._activeTab = "system";
  nextCard = makeCard("system", "normal", "clear");
  Card.testRender.call(card);
  const normal = current.content;
  nextCard = makeCard("system", "normal", "clear");
  Card.testRender.call(card);
  assert.notEqual(current.content, normal);
  assert.equal(replacements, 2);
});

test("both ATP journals and shortcuts use local sequence, not global ID", async () => {
  const card = journalCard();
  card._getFlexcCommunication = () => [
    { id: 1, name: "SPC Connect", atps: [{ id: 1, displayId: 1, sequenceId: 1, name: "Ethernet" }, { id: 2, displayId: 2, sequenceId: 2, name: "4G" }] },
    { id: 2, name: "HA", atps: [{ id: 3, displayId: 1, sequenceId: 1, name: "Home Assistant" }] },
  ];
  const state = card._logs();
  for (const kind of ["atp", "atp_network"]) {
    state.kind = kind; state.id = 2; state.atp = null;
    let request;
    card._hass.callWS = async (data) => {
      request = data.service_data;
      return { response: { log: kind, total: 0, entries: [] } };
    };
    assert.match(card._renderLogs(), /1 — Home Assistant/);
    assert.doesNotMatch(card._renderLogs(), /3 — Home Assistant/);
    await card._readPanelLog();
    assert.equal(request.id, 2);
    assert.equal(request.atp, 1);
  }
  card._atpStateLabel = () => null;
  card._formatDateTime = () => "";
  const html = card._renderFlexcCommunication();
  assert.match(html, /data-spc-log-kind="atp" data-spc-log-id="2" data-spc-log-atp="1"/);
  assert.match(html, /data-spc-log-kind="atp_network" data-spc-log-id="2" data-spc-log-atp="1"/);
});

test("zone selection groups by actual area, including tamper zones", () => {
  const card = journalCard();
  card._getAreas = () => [{ id: 1, numericId: 1, name: "Logis" }, { id: 2, numericId: 2, name: "Garage <test>" }];
  card._getZones = () => [{ zoneId: 1, areaId: 1, name: "TV" }, { zoneId: 7, areaId: 1, name: "Siren", zoneType: "tamper" }, { zoneId: 4, areaId: 2, name: "Garage" }];
  card._logs().kind = "zone";
  const html = card._renderLogs();
  assert.match(html, /<optgroup label="Logis">.*1 — TV.*7 — Siren.*<\/optgroup>/);
  assert.match(html, /<optgroup label="Garage &lt;test&gt;">.*4 — Garage.*<\/optgroup>/);
  assert.match(card._renderZoneRow(card._getZones()[1]), /data-spc-log-kind="zone" data-spc-log-id="7"/);
  assert.match(card._renderZoneRow(card._getZones()[1]), /aria-label="Journal de zone"/);
});

test("missing equipment disables selector and read without redundant instruction", () => {
  const card = journalCard();
  card._logs().kind = "access";
  const html = card._renderLogs();
  assert.match(html, /data-spc-log-select="id" disabled/);
  assert.match(html, /data-spc-log-read disabled/);
  assert.match(html, /Aucun équipement/);
  assert.doesNotMatch(html, /Sélectionnez un journal et lancez la lecture/);
});

test("ATP colors use message IDs, display timestamp once, preserve raw response and milliseconds", async () => {
  const card = journalCard();
  const state = card._logs();
  state.kind = "atp";
  const entry = { time: "2026-11-30T15:45:10+01:00", message_id: 31, text: "30/11/26 15:45:10: Échec polling" };
  card._hass.callWS = async () => ({ response: { log: "atp", total: 3, entries: [
    entry, { message_id: 30, text: "Polling OK" }, { message_id: 19, text: "TCP closed" },
  ] } });
  await card._readPanelLog();
  const cache = state.cache.get(card._logSelection(state).key);
  cache.duration = 23;
  const html = card._renderLogs();
  assert.match(html, /class="danger">Échec polling/);
  assert.match(html, /class="ok">Polling OK/);
  assert.match(html, /class="">TCP closed/);
  assert.doesNotMatch(html, /30\/11\/26 15:45:10:/);
  assert.equal(cache.response.entries[0].text, entry.text);
  assert.match(html, /23 ms/);
  cache.response.entries = [entry];
  assert.match(card._renderLogs(), /1 entrée sur 3/);
});

test("journal navigation reveals the horizontal tab and scrolls the card header", () => {
  const card = journalCard();
  let options;
  const active = { getBoundingClientRect: () => ({ left: 400, right: 475 }) };
  const tabs = { scrollLeft: 0, getBoundingClientRect: () => ({ left: 0, right: 320 }), querySelector: () => active };
  const header = { scrollIntoView: value => { options = value; } };
  card.querySelector = selector => selector.endsWith(".tabs") ? tabs : selector.endsWith(".header") ? header : null;
  card._revealLogNavigation();
  assert.equal(tabs.scrollLeft, 155);
  assert.equal(options.block, "start");
});

test("native select is not forcibly refocused after replacement and layout is bounded", () => {
  const source = read("../frontend/src/spc-flexc-logs.js");
  assert.doesNotMatch(source, /node\.focus\(/);
  assert.match(source, /grid-template-columns:minmax\(0,1fr\)/);
  assert.match(source, /select \{width:100%;min-width:0;box-sizing:border-box/);
});

test("shortcut navigation skips stale scroll restoration but normal render preserves it", () => {
  const frames = new Map();
  let next = 0;
  const Card = cardClass({ window: {
    customCards: [],
    requestAnimationFrame(fn) { frames.set(++next, fn); return next; },
    cancelAnimationFrame(id) { frames.delete(id); },
  } });
  const card = journalCard(Card);
  card._getAlarmEntity = () => null;
  card._updateZoneOperatingSummaries = () => {};
  card._showCardVersion = () => {};
  card._captureScrollPositions = () => [{ top: 100 }];
  let restores = 0, reveals = 0;
  card._restoreScrollPositions = () => { restores++; };
  card._revealLogNavigation = () => { reveals++; };
  card.getBoundingClientRect = () => ({ height: 300 });
  const frame = () => {
    const current = Array.from(frames.entries());
    for (const [id, fn] of current) {
      if (frames.delete(id)) fn();
    }
  };
  card._activeTab = "technical";
  Card.prototype._render.call(card);
  frame();
  assert.equal(restores, 1);
  card._activeTab = "logs";
  card._spcLogNavigateTop = true;
  Card.prototype._render.call(card);
  // A prior restoration can run before the queued new render; its offsets
  // must never be applied after the navigation render.
  frame();
  assert.equal(reveals, 1);
  const before = restores;
  frame(); frame();
  assert.equal(restores, before);
  assert.equal(card.style.minHeight, "");
  Card.prototype._render.call(card);
  frame(); frame(); frame();
  assert.ok(restores > before);
});

test("ATP selection uses backend sequence even if an earlier path is not visible", () => {
  const card = journalCard();
  card._getFlexcCommunication = () => [{ id: 1, name: "SPC Connect", atps: [
    { id: 9, displayId: 1, sequenceId: 2, name: "4G" },
    { id: 10, displayId: 2, name: "Unknown sequence" },
  ] }];
  const state = card._logs();
  state.kind = "atp";
  card._renderLogs();
  assert.equal(state.atp, 2);
  assert.match(card._renderLogs(), /2 — 4G/);
  assert.doesNotMatch(card._renderLogs(), /Unknown sequence/);
});

test("card translations have identical keys and placeholders in all five languages", () => {
  const translations = read("../frontend/src/spc-flexc-i18n.js");
  const dictionary = runInNewContext(translations + "\nSPC_FLEXC_CARD_TRANSLATIONS;", {
    window: {}, navigator: { language: "en" },
  });
  const keys = Object.keys(dictionary.en).sort();
  const placeholders = (value) => [...value.matchAll(/\{[^}]+\}/g)].map((match) => match[0]).sort();
  assert.deepEqual(Object.keys(dictionary).sort(), ["de", "en", "fr", "it", "sv"]);
  for (const language of Object.keys(dictionary)) {
    assert.deepEqual(Object.keys(dictionary[language]).sort(), keys, language);
    for (const key of keys) {
      assert.ok(dictionary[language][key].trim(), language + ": " + key);
      assert.deepEqual(placeholders(dictionary[language][key]), placeholders(dictionary.en[key]), language + ": " + key);
    }
  }
});

test("card selects Italian, Swedish and German locales, with English fallback", () => {
  const card = new (cardClass())();
  for (const [language, tab, count, model] of [
    ["it-IT", "Storici", "1 voce su 1", "Tastiera SPC"],
    ["sv-SE", "Loggar", "1 av 1 post", "SPC-manöverpanel"],
    ["fr-FR", "Journaux", "1 entrée sur 1", "Clavier SPC"],
    ["de-DE", "Ereignisspeicher", "1 von 1 Eintrag", "SPC-Bedienteil"],
    ["de-AT", "Ereignisspeicher", "1 von 1 Eintrag", "SPC-Bedienteil"],
    ["pt-PT", "Logs", "1 of 1 entry", "SPC Keypad"],
  ]) {
    card._hass = { states: {}, locale: { language } };
    assert.equal(card._t("logs.tab"), tab);
    assert.equal(card._t("logs.count_one_total", { count: 1, total: 1 }), count);
    assert.equal(card._xBusModelLabel("SPC Keypad"), model);
    assert.equal(card._xBusModelLabel("Unknown model"), "Unknown model");
  }
  const browserCard = new (cardClass({ navigator: { language: "sv-SE" } }))();
  assert.equal(browserCard._t("logs.tab"), "Loggar");
  browserCard._hass = { states: {}, locale: { language: "it" } };
  assert.equal(browserCard._t("logs.tab"), "Storici");
});

test("Ethernet counters use panel-scoped registry IDs, preserve zero and distinguish missing and unavailable", () => {
  const card = new (cardClass())();
  card._t = (key, vars = {}) => key + (vars.count === undefined ? "" : ":" + vars.count);
  const local = ["sensor.renamed_tx", "sensor.local_rx", "sensor.local_data"];
  card._panelEntityIds = () => new Set(local);
  card._scopedStates = () => [
    { entityId: local[0], registryEntry: { unique_id: "panel_a_ethernet_tx_packets" }, stateObj: { state: "0", attributes: { unit_of_measurement: "packets" } } },
    { entityId: local[1], registryEntry: { unique_id: "panel_a_ethernet_rx_packets" }, stateObj: { state: "unavailable", attributes: {} } },
    { entityId: local[2], registryEntry: { unique_id: "panel_a_ethernet_rx_bytes" }, stateObj: { state: "12.5", attributes: { unit_of_measurement: "MB" } } },
    { entityId: "sensor.other_panel", registryEntry: { unique_id: "panel_b_ethernet_tx_bytes" }, stateObj: { state: "999999", attributes: { unit_of_measurement: "B" } } },
  ];
  const html = card._renderEthernetCounters();
  assert.match(html, /data-system-detail-key="ethernet-counters"/);
  assert.match(html, /network.raw_count:2/);
  assert.match(html, /0 network\.unit\.packet\.other/);
  assert.match(html, /12\.5 network\.unit\.MB/);
  assert.match(html, /system.state_unknown/);
  assert.match(html, /system.entity_missing/);
  assert.match(html, /network.enable_hint/);
  assert.doesNotMatch(html, /999999/);
});

test("Ethernet counters show activation guidance when absent, not when scope is unknown", () => {
  const card = new (cardClass())();
  card._t = (key, vars = {}) => key + (vars.count === undefined ? "" : ":" + vars.count);
  card._scopedStates = () => [];
  card._panelEntityIds = () => new Set();
  assert.match(card._renderEthernetCounters(), /network.raw_count:0/);
  assert.match(card._renderEthernetCounters(), /network.enable_hint/);
  card._panelEntityIds = () => null;
  assert.match(card._renderEthernetCounters(), /system.state_unknown/);
  assert.doesNotMatch(card._renderEthernetCounters(), /network.enable_hint/);
});


test("Ethernet packet counts are localized exactly in the five card languages", () => {
  const card = new (cardClass())();
  for (const [language, one, many] of [
    ["fr-FR", "paquet", "paquets"],
    ["en-US", "packet", "packets"],
    ["it-IT", "pacchetto", "pacchetti"],
    ["sv-SE", "paket", "paket"],
    ["de-DE", "Paket", "Pakete"],
    ["de-AT", "Paket", "Pakete"],
  ]) {
    card._hass = { locale: { language } };
    for (const count of ["0", "1", "85482561", "9007199254740993"]) {
      const expected = new Intl.NumberFormat(language).format(BigInt(count));
      assert.equal(card._formatEthernetCounter("tx_packets", {
        state: count, attributes: { unit_of_measurement: "packets" },
      }), expected + " " + (count === "1" ? one : many));
    }
  }
});

test("Ethernet data sizes respect actual SI and IEC units without double conversion", () => {
  const card = new (cardClass())();
  const format = (state, unit) => card._formatEthernetCounter("rx_bytes", {
    state, attributes: { unit_of_measurement: unit },
  });
  card._hass = { locale: { language: "fr-FR" } };
  assert.equal(format("924606397", "B"), "924,61 Mo");
  assert.equal(format("385624543", "B"), "385,62 Mo");
  assert.equal(format("1000000000", "B"), "1 Go");
  assert.equal(format("999", "B"), "999 o");
  assert.equal(format("1000", "B"), "1 ko");
  assert.equal(format("999999", "B"), "1 Mo");
  assert.equal(format("12.5", "MB"), "12,5 Mo");
  assert.equal(format("0.5", "GB"), "500 Mo");
  assert.equal(format("1024", "MiB"), "1 Gio");
  assert.equal(format("1.5", "GiB"), "1,5 Gio");
  assert.equal(format("0.5", "KiB"), "512 o");
  assert.equal(format("0", "MiB"), "0 o");
  for (const language of ["en-US", "it-IT", "sv-SE", "de-DE", "de-AT"]) {
    card._hass = { locale: { language } };
    const number = new Intl.NumberFormat(language, { maximumFractionDigits: 2 }).format(924.606397);
    assert.equal(format("924606397", "B"), number + " MB");
    assert.equal(format("1024", "MiB"), "1 GiB");
  }
  card._hass = { locale: { language: "de-DE" } };
  assert.equal(format("924606397", "B"), "924,61 MB");
  assert.equal(format("1000000000", "B"), "1 GB");
  card._hass = { locale: { language: "pt-PT" } };
  assert.equal(format("1000000", "B"), "1 MB");
  card._hass = { locale: { language: "fr_FR" } };
  assert.equal(format("1500000", "B"), "1,5 Mo");
  card._hass = { locale: { language: "fr-!" } };
  assert.equal(format("1500000", "B"), "1,5 Mo");
});

test("Ethernet formatting preserves unknown units and rejects invalid numeric states", () => {
  const card = new (cardClass())();
  card._hass = { locale: { language: "en" } };
  const format = (key, state, unit) => card._formatEthernetCounter(key, {
    state, attributes: { unit_of_measurement: unit },
  });
  assert.equal(card._formatEthernetCounter("rx_bytes", undefined), null);
  for (const state of ["", "unknown", "unavailable", "NaN", "Infinity", "-1", "0x10", "1e999"]) {
    assert.equal(format("rx_bytes", state, "B"), null);
  }
  assert.equal(format("rx_packets", "1.5", "packets"), null);
  assert.equal(format("rx_bytes", "12", "custom"), "12 custom");
  assert.equal(format("rx_bytes", "12", ""), "12");
  assert.equal(format("rx_packets", "12", "custom"), "12 custom");
});

function clockFixture(options = {}) {
  const Card = options.Card || cardClass({ window: {
    customCards: [], confirm: options.confirm || (() => true),
  } });
  const card = new Card();
  const scope = options.scope || "panel-a";
  const alarm = "alarm_control_panel.test";
  const sensor = "sensor.renamed_clock";
  const connection = "binary_sensor.renamed_link";
  const entries = [
    { entity_id: sensor, config_entry_id: scope, unique_id: scope + "_clock_offset" },
    { entity_id: connection, config_entry_id: scope, unique_id: scope + "_flexc_connection" },
    { entity_id: "sensor.other_panel", config_entry_id: "panel-b", unique_id: "panel-b_clock_offset" },
  ];
  card._config = { entity: alarm, show_controls: true, confirm_actions: false };
  card._diagnosticScopeForEntity = alarm;
  card._diagnosticScope = {
    selected: { platform: "spc_flexc", config_entry_id: scope },
    integrationEntityIds: new Set(entries.map(entry => entry.entity_id)),
    entryMap: new Map(entries.map(entry => [entry.entity_id, entry])),
  };
  card._hass = {
    user: { id: "admin", is_admin: true },
    connected: true,
    locale: { language: "en" },
    services: { spc_flexc: { set_clock: {} } },
    states: {
      [alarm]: { state: "disarmed", attributes: { friendly_name: "Test panel" } },
      [sensor]: { state: "-4" }, [connection]: { state: "on" },
      "sensor.other_panel": { state: "900" },
    },
    callWS: options.callWS || (async () => ({ response: { clock_offset: 0 } })),
  };
  card._render = () => {};
  return { card, scope, sensor, connection, alarm, Card };
}

test("clock diagnostics preserve signed offsets, zero and the three-second indication", () => {
  const { card, sensor } = clockFixture();
  for (const [state, expected, css] of [
    ["-4", "-4 s", "warning"], ["4", "+4 s", "warning"],
    ["-3", "-3 s", "ok"], ["3", "+3 s", "ok"], ["0", "0 s", "ok"],
  ]) {
    card._hass.states[sensor].state = state;
    const html = card._renderPanelClock();
    const summary = html.match(/<summary>([\s\S]*?)<\/summary>/)?.[1];
    assert.ok(summary?.includes('clock-offset ' + css + '">' + expected), state);
  }
  for (const state of ["unknown", "unavailable", "", "Infinity", "0x10", "NaN"]) {
    card._hass.states[sensor].state = state;
    assert.equal(card._clockContext().offset, null);
    assert.match(card._renderPanelClock(), /State unavailable/);
  }
});

test("clock sensor and connection are matched only to the selected registry entry", () => {
  const { card, sensor, connection } = clockFixture();
  assert.equal(card._clockContext().offset, -4);
  card._diagnosticScope.entryMap.delete(sensor);
  assert.equal(card._clockContext().offset, null);
  assert.match(card._renderPanelClock(), /Entity not exposed/);
  assert.equal(card._clockCanSet(), true);
  card._hass.states[connection].state = "off";
  assert.equal(card._clockCanSet(), false);
  assert.match(card._renderPanelClock(), /disabled/);
  card._diagnosticScopeForEntity = "alarm_control_panel.other";
  assert.equal(card._clockContext().scope, null);
  assert.equal(card._clockCanSet(), false);
});

test("clock rendering is read-only and controls require an administrator", async () => {
  let calls = 0;
  const { card, scope } = clockFixture({ callWS: async () => { calls++; } });
  card._hass.user.is_admin = false;
  assert.doesNotMatch(card._renderPanelClock(), /data-spc-clock-set/);
  await card._setPanelClock(scope);
  card._hass.user.is_admin = true;
  card._config.show_controls = false;
  assert.doesNotMatch(card._renderPanelClock(), /data-spc-clock-set/);
  await card._setPanelClock(scope);
  card._config.show_controls = true;
  card._hass.services = {};
  assert.equal(card._clockCanSet(), false);
  await card._setPanelClock(scope);
  assert.equal(calls, 0);
});

test("clock synchronization confirms even when other confirmations are disabled", async () => {
  let confirmations = 0;
  let calls = 0;
  const { card, scope } = clockFixture({
    confirm: (message) => { confirmations++; assert.match(message, /Test panel/); return false; },
    callWS: async () => { calls++; },
  });
  await card._setPanelClock("panel-b");
  await card._setPanelClock(scope);
  assert.equal(confirmations, 1);
  assert.equal(calls, 0);
});

test("clock action returns real read-back, locks duplicates and permits a later manual action", async () => {
  let resolve;
  const requests = [];
  const { card, scope, Card } = clockFixture({ callWS: (request) => {
    requests.push(JSON.parse(JSON.stringify(request)));
    return new Promise(r => { resolve = r; });
  } });
  const other = clockFixture({ Card }).card;
  const pending = card._setPanelClock(scope);
  assert.equal(card._clockCanSet(), false);
  assert.equal(other._clockCanSet(), false);
  await card._setPanelClock(scope);
  await other._setPanelClock(scope);
  assert.equal(requests.length, 1);
  assert.deepEqual(requests[0], {
    type: "call_service", domain: "spc_flexc", service: "set_clock",
    service_data: { config_entry_id: scope }, return_response: true,
  });
  resolve({ response: { clock_offset: -2 } });
  await pending;
  assert.match(card._renderPanelClock(), /Offset read back: -2 s/);
  assert.equal(card._clockContext().offset, -4);
  const next = card._setPanelClock(scope);
  assert.equal(requests.length, 2);
  resolve({ response: { clock_offset: 0 } });
  await next;
  assert.match(card._renderPanelClock(), /Offset read back: 0 s/);
});

test("clock errors, missing read-back and malformed responses never retry or claim success", async () => {
  let calls = 0;
  const { card, scope } = clockFixture();
  for (const [handler, pattern] of [
    [async () => { throw new Error("<timeout>"); }, /Synchronization not confirmed: &lt;timeout&gt;/],
    [async () => ({ response: { clock_offset: null } }), /could not be read back/],
    [async () => ({ response: {} }), /Unexpected response/],
  ]) {
    card._hass.callWS = async () => { calls++; return handler(); };
    await card._setPanelClock(scope);
    assert.match(card._renderPanelClock(), pattern);
    assert.doesNotMatch(card._renderPanelClock(), /Offset read back:/);
    assert.equal(card._clockCanSet(), true);
  }
  assert.equal(calls, 3);
});

test("clock feedback is discarded when panel or user changes during a command", async () => {
  let resolve;
  const { card, scope } = clockFixture({ callWS: () => new Promise(r => { resolve = r; }) });
  const first = card._setPanelClock(scope);
  card._scopeGeneration = 1;
  resolve({ response: { clock_offset: 0 } });
  await first;
  assert.equal(card._clockFeedback, null);
  const second = card._setPanelClock(scope);
  card._hass.user = { id: "viewer", is_admin: false };
  resolve({ response: { clock_offset: 1 } });
  await second;
  assert.equal(card._clockFeedback, null);
  assert.doesNotMatch(card._renderPanelClock(), /data-spc-clock-set|Offset read back:/);
});

test("clock diagnostics use all five card languages and preserve German terminology", () => {
  const { card } = clockFixture();
  for (const [language, title, offset] of [
    ["en", "Panel clock", "Clock offset"],
    ["fr", "Horloge de la centrale", "Décalage de l’horloge"],
    ["it", "Orologio della centrale", "Scostamento orologio"],
    ["sv", "Centralapparatens klocka", "Tidsavvikelse"],
    ["de-DE", "Uhr der Zentrale", "Zeitverschiebung"],
  ]) {
    card._hass.locale.language = language;
    const html = card._renderPanelClock();
    assert.ok(html.includes(title), language);
    assert.ok(html.includes(offset), language);
    assert.doesNotMatch(html, /clock\.(title|offset|note|sync)/);
    assert.ok(!card._t("clock.confirm", { panel: "Test" }).includes("{panel}"));
  }
});

test("clock details are initially collapsed with signed offset in the summary and controls in the body", () => {
  const { card } = clockFixture();
  const html = card._renderPanelClock();
  assert.match(html, /<details class="system-detail-card" data-system-detail-key="panel-clock">/);
  const summary = html.match(/<summary>([\s\S]*?)<\/summary>/)?.[1];
  assert.ok(summary);
  assert.match(summary, /Clock offset:.*-4 s/);
  assert.doesNotMatch(summary, /data-spc-clock-set|<button/);
  assert.match(html, /<\/summary>\s*<div class="system-detail-body">[\s\S]*data-spc-clock-set="panel-a"[\s\S]*<\/details>/);
});

test("clock warning uses a scoped orange color rather than the general warning theme color", () => {
  const { card } = clockFixture();
  const css = card._styles();
  assert.match(css, /\[data-technical-section="panel-clock"\] \.warning\s*\{\s*color: var\(--orange-color, #ff9800\);/);
});

test("clock details retain their open state during diagnostic rerenders", () => {
  // Exercise the existing responsive renderer's details preservation wrapper.
  const responsive = read("../frontend/src/spc-flexc-responsive.js");
  const original = { dataset: { systemDetailKey: "panel-clock" }, open: true };
  const replaced = { dataset: { systemDetailKey: "panel-clock" }, open: false };
  const other = { dataset: { systemDetailKey: "ethernet-counters" }, open: false };
  const before = [original, other];
  const after = [replaced, other];
  class MockCard {
    _styles() { return ""; }
    _renderTechnicalSystem() { return ""; }
    _render() { this.nodes = after; }
    querySelectorAll(selector) {
      return selector.endsWith("[open]") ? this.nodes.filter(node => node.open) : this.nodes;
    }
  }
  runInNewContext(responsive, { SpcFlexCCard: MockCard });
  const card = new MockCard();
  card.nodes = before;
  card._render();
  assert.equal(replaced.open, true);
  assert.equal(other.open, false);
  replaced.open = false;
  card._render();
  assert.equal(replaced.open, false);
});

test("Ethernet cumulative rows and boot diagnostics stay panel scoped", () => {
  const card = new (cardClass())();
  card._t = (key, vars = {}) => key + (vars.count === undefined ? "" : ":" + vars.count);
  card._panelEntityIds = () => new Set(["sensor.total", "sensor.boot", "sensor.age"]);
  card._formatDateTime = (value) => value && value !== "unknown" ? value : null;
  card._scopedStates = () => [
    { entityId: "sensor.total", registryEntry: { unique_id: "panel_a_ethernet_tx_packets_total" }, stateObj: { state: "4294967297", attributes: { unit_of_measurement: "packets" } } },
    { entityId: "sensor.boot", registryEntry: { unique_id: "panel_a_last_observed_boot" }, stateObj: { state: "2026-01-01T00:00:00Z", attributes: {} } },
    { entityId: "sensor.age", registryEntry: { unique_id: "panel_a_observed_boot_age" }, stateObj: { state: "3600", attributes: { unit_of_measurement: "s" } } },
    { entityId: "sensor.foreign", registryEntry: { unique_id: "panel_b_ethernet_rx_bytes_total" }, stateObj: { state: "987654321", attributes: { unit_of_measurement: "B" } } },
  ];
  const html = card._renderEthernetCounters();
  assert.match(html, /network.raw_count:0/);
  assert.match(html, /network.total_title/);
  assert.match(html, /network.unit.packet.other/);
  assert.match(html, /network.total_count:1/);
  assert.doesNotMatch(html, /2026-01-01T00:00:00Z|3600 s|network.last_boot/);
  const boot = card._renderPanelBoot();
  assert.match(boot, /2026-01-01T00:00:00Z/);
  assert.match(boot, /1 network.duration.hour/);
  assert.doesNotMatch(html, /987654321/);
});

test("Ethernet availability counts all four raw and all four cumulative counters independently", () => {
  const card = new (cardClass())();
  card._t = (key, vars = {}) => key + (vars.count === undefined ? "" : ":" + vars.count);
  const states = ["tx_packets", "tx_bytes", "rx_packets", "rx_bytes"].flatMap(key =>
    ["", "_total"].map(suffix => ({
      entityId: `sensor.${key}${suffix}`,
      registryEntry: { unique_id: `panel_a_ethernet_${key}${suffix}` },
      stateObj: { state: "0", attributes: { unit_of_measurement: key.endsWith("bytes") ? "B" : "packets" } },
    }))
  );
  card._panelEntityIds = () => new Set(states.map(({ entityId }) => entityId));
  card._scopedStates = () => states;
  assert.match(card._renderEthernetCounters(), /network.raw_count:4 · network.total_count:4/);
  states[1].stateObj.state = "unavailable";
  assert.match(card._renderEthernetCounters(), /network.raw_count:4 · network.total_count:3/);
  assert.doesNotMatch(card._renderEthernetCounters(), /network.enable_hint/);
});

test("Observed boot distinguishes missing and unknown, independently of Ethernet", () => {
  const card = new (cardClass())();
  card._t = key => key;
  card._scopedStates = () => [
    { entityId: "sensor.boot", registryEntry: { unique_id: "panel_a_last_observed_boot" }, stateObj: { state: "unknown", attributes: {} } },
    { entityId: "sensor.other_age", registryEntry: { unique_id: "panel_b_observed_boot_age" }, stateObj: { state: "98765", attributes: {} } },
  ];
  card._panelEntityIds = () => new Set(["sensor.boot"]);
  const html = card._renderPanelBoot();
  assert.match(html, /data-system-detail-key="panel-boot"/);
  assert.match(html, /system.state_unknown/);
  assert.match(html, /system.entity_missing/);
  assert.match(html, /network.enable_hint/);
  assert.doesNotMatch(html, /98765/);
  card._panelEntityIds = () => null;
  assert.doesNotMatch(card._renderPanelBoot(), /network.enable_hint|system.entity_missing/);
});

test("boot age adapts at second, minute, hour and day boundaries", () => {
  const card = new (cardClass())();
  card._hass = { locale: { language: "fr-FR" } };
  const format = (state, unit = "s") => card._formatObservedBootAge({
    state: String(state), attributes: { unit_of_measurement: unit },
  });
  for (const [seconds, expected] of [
    [0, "0 s"], [1, "1 s"], [59, "59 s"], [60, "1 min"],
    [61, "1 min 1 s"], [359, "5 min 59 s"], [3599, "59 min 59 s"],
    [3600, "1 h"], [3725, "1 h 2 min"], [86399, "23 h 59 min"],
    [86400, "1 j"], [90061, "1 j 1 h"], [1209600, "14 j"],
    [3599.99, "59 min 59 s"],
  ]) assert.equal(format(seconds), expected);
  // Respect HA-converted duration units, not only the native seconds unit.
  assert.equal(format(1.5, "min"), "1 min 30 s");
  assert.equal(format(1.5, "h"), "1 h 30 min");
  assert.equal(format(1.5, "d"), "1 j 12 h");
  assert.equal(format(2, "w"), "14 j");
  assert.equal(format(1500, "ms"), "1 s");
  assert.equal(format(1500000, "μs"), "1 s");
});

test("boot age uses the five card languages with fallback", () => {
  const card = new (cardClass())();
  for (const [language, minute, hour, day] of [
    ["fr-FR", "5 min 59 s", "1 h 2 min", "1 j 1 h"],
    ["en-GB", "5 min 59 s", "1 h 2 min", "1 d 1 h"],
    ["de-DE", "5 Min. 59 Sek.", "1 Std. 2 Min.", "1 T 1 Std."],
    ["it-IT", "5 min 59 s", "1 h 2 min", "1 g 1 h"],
    ["sv-SE", "5 min 59 s", "1 tim 2 min", "1 d 1 tim"],
    ["xx", "5 min 59 s", "1 h 2 min", "1 d 1 h"],
  ]) {
    card._hass = { locale: { language } };
    const format = (state) => card._formatObservedBootAge({
      state: String(state), attributes: { unit_of_measurement: "s" },
    });
    assert.equal(format(359), minute, language);
    assert.equal(format(3725), hour, language);
    assert.equal(format(90061), day, language);
  }
});

test("invalid and unavailable boot ages never fabricate zero or seconds", () => {
  const card = new (cardClass())();
  assert.equal(card._formatObservedBootAge(undefined), null);
  for (const state of ["unknown", "unavailable", "", "  ", "-1", "NaN", "Infinity",
    "0x10", "3,5", "1e999", "9007199254740992", null]) {
    assert.equal(card._formatObservedBootAge({ state, attributes: { unit_of_measurement: "s" } }), null);
  }
  for (const unit of ["", "m", "y", "bogus", "constructor"]) {
    assert.equal(card._formatObservedBootAge({ state: "359", attributes: { unit_of_measurement: unit } }), null);
  }
  card._panelEntityIds = () => new Set(["sensor.age"]);
  card._scopedStates = () => [{
    entityId: "sensor.age", registryEntry: { unique_id: "panel_a_observed_boot_age" },
    stateObj: { state: "unavailable", attributes: { unit_of_measurement: "s" } },
  }];
  card._t = key => key;
  const html = card._renderPanelBoot();
  assert.match(html, /network.boot_age[\s\S]*system.state_unknown/);
  assert.doesNotMatch(html, /0 network.duration.second/);
});
