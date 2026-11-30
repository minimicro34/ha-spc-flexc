/* Read-only, on-demand panel journals. No persistent log storage. */
const SPC_LOG_KINDS = ["system", "zone", "wireless", "access", "ats", "ats_network", "atp", "atp_network"];
const SPC_LOG_LIMITS = [10, 50, 100, 250];
const SPC_LOG_PAGE_SIZE = 25;
const SPC_LOG_CACHE_SIZE = 12;
const spcLogBaseRender = SpcFlexCCard.prototype._render;
const spcLogBaseStyles = SpcFlexCCard.prototype._styles;
const spcLogBaseSetConfig = SpcFlexCCard.prototype.setConfig;
const spcLogBaseHass = Object.getOwnPropertyDescriptor(SpcFlexCCard.prototype, "hass");
const spcLogBusy = new Set();
const spcLogSessions = new Map();
const spcLogViews = new Set();
const SPC_LOG_PANEL_CACHE_SIZE = 8;
let spcLogUser = null;
const spcLogBaseConnect = SpcFlexCCard.prototype.connectedCallback;
const spcLogBaseDisconnect = SpcFlexCCard.prototype.disconnectedCallback;

function spcLogSyncUser(hass) {
  const user = hass?.user?.is_admin ? hass.user.id || null : null;
  if (user !== spcLogUser) {
    for (const state of spcLogSessions.values()) {
      state.cache.clear();
      state.errors.clear();
    }
    spcLogSessions.clear();
    spcLogUser = user;
  }
  return user;
}

function spcLogNotify(card, scope) {
  for (const view of spcLogViews) {
    if (view !== card && view._logScope() === scope) view._render();
  }
  if (card.isConnected !== false && card._logScope() === scope) card._render();
}

SpcFlexCCard.prototype.connectedCallback = function () {
  spcLogViews.add(this);
  spcLogBaseConnect.call(this);
  this._render();
};

SpcFlexCCard.prototype.disconnectedCallback = function () {
  spcLogViews.delete(this);
  this._stopLogTimer();
  this._resetLogs();
  spcLogBaseDisconnect.call(this);
};

function spcLogResistance(raw, locale) {
  // SPC4300 3.16.1: 46/93 correspond to approximately 4.6/9.3 kΩ.
  // Keep the original value visible; other firmware has not been verified.
  if (!Number.isInteger(raw) || raw < 0) return "—";
  const ohms = raw * 100;
  const kilo = ohms >= 1000;
  return new Intl.NumberFormat(locale, { maximumFractionDigits: 1 }).format(kilo ? ohms / 1000 : ohms) + (kilo ? " kΩ" : " Ω");
}

function spcLogDate(value, locale, timeZone) {
  if (!value) return "—";
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return "—";
  return new Intl.DateTimeFormat(locale, {
    dateStyle: "short", timeStyle: "medium", ...(timeZone ? { timeZone } : {}),
  }).format(date);
}

SpcFlexCCard.prototype._logScope = function () {
  if (!this._hass?.user?.is_admin || !this._panelEntityIds()) return null;
  if (this._diagnosticScopeForEntity !== this._config?.entity) return null;
  return this._diagnosticScope?.selected?.config_entry_id || null;
};

SpcFlexCCard.prototype._resetLogs = function () {
  this._logState = null;
};

SpcFlexCCard.prototype.setConfig = function (config) {
  if (this._config?.entity !== config.entity) this._resetLogs();
  spcLogBaseSetConfig.call(this, config);
};

Object.defineProperty(SpcFlexCCard.prototype, "hass", {
  ...spcLogBaseHass,
  set(hass) {
    spcLogSyncUser(hass);
    if (this._hass?.user?.id !== hass?.user?.id || !hass?.user?.is_admin) this._resetLogs();
    spcLogBaseHass.set.call(this, hass);
  },
});

SpcFlexCCard.prototype._logs = function () {
  const scope = this._logScope();
  const user = spcLogSyncUser(this._hass);
  if (!scope || !user) { this._resetLogs(); return null; }
  let state = spcLogSessions.get(scope);
  if (!state) {
    // Bound the page-level cache and never evict a request in flight.
    for (const [key, previous] of spcLogSessions) {
      if (spcLogSessions.size < SPC_LOG_PANEL_CACHE_SIZE) break;
      if (!previous.pending) spcLogSessions.delete(key);
    }
    if (spcLogSessions.size >= SPC_LOG_PANEL_CACHE_SIZE) {
      this._resetLogs();
      return null;
    }
    state = { scope, user, kind: "system", id: null, atp: null, limit: 100, page: 0, cache: new Map(), pending: null, errors: new Map(), expanded: new Set() };
  }
  spcLogSessions.delete(scope);
  spcLogSessions.set(scope, state);
  this._logState = state;
  return state;
};

SpcFlexCCard.prototype._logOptions = function (kind, id) {
  const normalize = (items, max = 999) => items.filter((item) => Number.isInteger(Number(item.id)) && Number(item.id) >= 1 && Number(item.id) <= max)
    .map((item) => ({ id: Number(item.id), name: item.name || String(item.id) }));
  if (kind === "zone") return normalize(this._getZones().map((zone) => ({ id: zone.zoneId, name: zone.name })));
  if (kind === "access") return normalize(this._getDoors());
  if (["system", "wireless"].includes(kind)) return [];
  const ats = this._getFlexcCommunication().filter((item) => !item.ungrouped);
  if (kind === "paths") return normalize(ats.find((item) => Number(item.id) === Number(id))?.atps || [], 16);
  if (kind.startsWith("ats") || kind.startsWith("atp")) return normalize(ats);
  return [];
};

SpcFlexCCard.prototype._logSelection = function (state) {
  const needsId = !["system", "wireless"].includes(state.kind);
  const needsAtp = state.kind.startsWith("atp");
  const options = this._logOptions(state.kind);
  if (!options.some((item) => item.id === state.id)) state.id = options[0]?.id ?? null;
  const paths = needsAtp ? this._logOptions("paths", state.id) : [];
  if (!paths.some((item) => item.id === state.atp)) state.atp = paths[0]?.id ?? null;
  const valid = (!needsId || state.id !== null) && (!needsAtp || state.atp !== null);
  const key = JSON.stringify([state.kind, state.id, state.atp, state.limit]);
  return { needsId, needsAtp, options, paths, valid, key };
};

SpcFlexCCard.prototype._readPanelLog = async function () {
  const state = this._logs();
  if (!state || state.pending || spcLogBusy.has(state.scope)) return;
  const requestedId = state.id, requestedAtp = state.atp;
  const selected = this._logSelection(state);
  if ((selected.needsId && requestedId != null && state.id !== requestedId) ||
      (selected.needsAtp && requestedAtp != null && state.atp !== requestedAtp)) {
    this._render();
    return;
  }
  if (!selected.valid) return;
  const { key } = selected;
  const data = { config_entry_id: state.scope, log: state.kind, limit: state.limit };
  if (selected.needsId) data.id = state.id;
  if (selected.needsAtp) data.atp = state.atp;
  state.pending = { key, started: Date.now() };
  state.errors.delete(key);
  spcLogBusy.add(state.scope);
  spcLogNotify(this, state.scope);
  const started = state.pending.started;
  const stillAuthorized = () => spcLogUser === state.user && spcLogSessions.get(state.scope) === state;
  try {
    const result = await this._hass.callWS({
      type: "call_service", domain: "spc_flexc", service: "get_log",
      service_data: data, return_response: true,
    });
    if (!stillAuthorized()) return;
    const response = result?.response;
    if (response?.log !== data.log || !Array.isArray(response.entries) || !Number.isInteger(response.total)) {
      throw new Error(this._t("logs.invalid"));
    }
    state.cache.delete(key);
    state.cache.set(key, { response, readAt: new Date().toISOString(), duration: Math.max(0, Date.now() - started) });
    while (state.cache.size > SPC_LOG_CACHE_SIZE) state.cache.delete(state.cache.keys().next().value);
    if (JSON.stringify([state.kind, state.id, state.atp, state.limit]) === key) { state.page = 0; state.expanded.clear(); }
  } catch (error) {
    if (stillAuthorized()) {
      state.errors.clear();
      state.errors.set(key, String(error?.message || error));
    }
  } finally {
    state.pending = null;
    spcLogBusy.delete(state.scope);
    spcLogNotify(this, state.scope);
  }
};

SpcFlexCCard.prototype._logShortcut = function (kind, id, atp = null) {
  if (!this._logScope()) return "";
  const state = this._logs();
  const disabled = !state || state.pending || spcLogBusy.has(state.scope);
  if (!Number.isInteger(Number(id)) || Number(id) < 1 || Number(id) > 999) return "";
  if (kind.startsWith("atp") && (!Number.isInteger(Number(atp)) || Number(atp) < 1 || Number(atp) > 16)) return "";
  const label = this._escapeHtml(this._t("logs." + kind));
  return `<button type="button" class="spc-log-button" data-spc-log-kind="${kind}" data-spc-log-id="${Number(id)}" data-spc-log-atp="${atp == null ? "" : Number(atp)}" ${disabled ? "disabled" : ""} title="${label}">${label}</button>`;
};

SpcFlexCCard.prototype._renderLogs = function () {
  const state = this._logs();
  const esc = (value) => this._escapeHtml(value);
  const t = (key, vars) => esc(this._t("logs." + key, vars));
  if (!state) return `<div class="empty-state">${t("scope")}</div>`;
  const selection = this._logSelection(state);
  const cached = state.cache.get(selection.key);
  const busy = state.pending || spcLogBusy.has(state.scope);
  const option = (value, label, selected) => `<option value="${esc(value)}" ${selected ? "selected" : ""}>${esc(label)}</option>`;
  const select = (field, label, options) => `<label>${t(label)}<select data-spc-log-select="${field}">${options}</select></label>`;
  const equipment = (items, current) => items.map((item) => option(item.id, item.id + " — " + item.name, item.id === current)).join("");
  const date = (value) => spcLogDate(value, this._locale(), this._hass?.config?.time_zone);
  const rows = cached?.response.entries || [];
  const pageCount = Math.max(1, Math.ceil(rows.length / SPC_LOG_PAGE_SIZE));
  state.page = Math.min(state.page, pageCount - 1);
  const start = state.page * SPC_LOG_PAGE_SIZE;
  const entries = rows.slice(start, start + SPC_LOG_PAGE_SIZE).map((entry, index) => {
    const rowIndex = start + index;
    const details = Object.entries(entry).filter(([key, value]) => key !== "text" && key !== "time" && value != null);
    const expanded = details.length > 0 && state.expanded.has(rowIndex);
    const text = entry.text || (state.kind === "zone" ? (entry.input === 0 ? this._t("logs.closed") : entry.input === 1 ? this._t("logs.open") : this._t("logs.input") + ": " + (entry.input ?? "—")) : entry.event_id != null ? "Event ID " + entry.event_id : entry.type_name || (entry.message_id != null ? "MSG " + entry.message_id : this._t("logs.record")));
    const meta = ["area_name", "zone_name", "door_name", "user_name", "radio_id", "status", "battery", "signal", "receiver_id"].filter((key) => entry[key] != null).map((key) => t(key) + ": " + esc(entry[key])).join(" · ");
    const resistance = state.kind === "zone" ? `<strong>${esc(spcLogResistance(entry.resistance, this._locale()))}</strong>` : "";
    const status = state.kind === "ats_network" ? ({3:"danger",4:"ok"}[entry.message_id] || "") : state.kind === "atp_network" ? ({1:"danger",2:"ok"}[entry.message_id] || "") : "";
    const head = `<span><small>${esc(date(entry.time))}</small><span class="${status}">${esc(text)}</span>${meta ? "<small>" + meta + "</small>" : ""}</span>${resistance}`;
    return `<div class="spc-log-record">${details.length ? `<button type="button" data-spc-log-row="${rowIndex}" class="spc-log-record-head" aria-expanded="${expanded}">${head}<ha-icon icon="mdi:chevron-${expanded ? "up" : "down"}"></ha-icon></button>` : `<div class="spc-log-record-head">${head}</div>`}${expanded ? `<dl>${details.map(([key,value]) => `<dt>${esc(key)}</dt><dd>${esc(value)}</dd>`).join("")}</dl>` : ""}</div>`;
  }).join("");
  return `<div class="spc-logs">
    <div class="spc-log-controls">
      ${select("kind", "kind", SPC_LOG_KINDS.map((kind) => option(kind, this._t("logs." + kind), state.kind === kind)).join(""))}
      ${selection.needsId ? select("id", state.kind === "zone" ? "zone" : state.kind === "access" ? "door" : "ats_select", equipment(selection.options, state.id)) : ""}
      ${selection.needsAtp ? select("atp", "atp_select", equipment(selection.paths, state.atp)) : ""}
      ${select("limit", "limit", SPC_LOG_LIMITS.map((limit) => option(limit, limit, state.limit === limit)).join(""))}
      <button type="button" class="spc-log-button spc-log-primary" data-spc-log-read ${busy || !selection.valid ? "disabled" : ""}>${t(cached ? "refresh" : "read")}</button>
    </div>
    <small>${t("limit_hint")}</small>
    ${!selection.valid ? `<p>${t("none")}</p>` : ""}
    ${busy ? `<div role="status" class="spc-log-progress"><span class="spc-log-spinner"></span>${t("busy")} ${state.pending ? `<span data-spc-log-elapsed>0 s</span>` : ""}</div>` : ""}
    ${state.errors.has(selection.key) ? `<p role="alert" class="danger">${t("failed")}: ${esc(state.errors.get(selection.key))}</p>` : ""}
    ${cached ? `<small>${t("count", {count: rows.length, total: cached.response.total})} · ${t("last")}: ${esc(date(cached.readAt))}${Number.isFinite(cached.duration) ? ` · ${t("duration")}: ${esc(new Intl.NumberFormat(this._locale(), { maximumFractionDigits: 1 }).format(cached.duration / 1000))} s` : ""}</small>${state.kind === "zone" ? `<small>${t("resistance_hint")}</small>` : ""}${rows.length ? entries : `<p>${t("empty")}</p>`}${pageCount > 1 ? `<div class="spc-log-pagination"><button type="button" class="spc-log-button" data-spc-log-page="-1" ${state.page === 0 ? "disabled" : ""}>${t("previous")}</button><span>${state.page+1} / ${pageCount}</span><button type="button" class="spc-log-button" data-spc-log-page="1" ${state.page+1 === pageCount ? "disabled" : ""}>${t("next")}</button></div>` : ""}` : `<p>${t("idle")}</p>`}
  </div>`;
};

SpcFlexCCard.prototype._styles = function () {
  return spcLogBaseStyles.call(this) + `<style>
    .spc-logs,.spc-log-record-head>span {display:grid;gap:8px;min-width:0}
    .spc-log-controls {display:flex;flex-wrap:wrap;gap:10px;align-items:end}
    .spc-log-controls label {display:grid;gap:4px;flex:1 1 130px;min-width:0}
    .spc-log-controls select,.spc-log-button {font:inherit;color:var(--primary-text-color);background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:8px;padding:8px;max-width:100%}
    .spc-log-button {cursor:pointer;font-size:12px}
    .spc-log-button:disabled {opacity:.5;cursor:default}
    .spc-log-primary {background:var(--primary-color);color:var(--text-primary-color,#fff);border-color:var(--primary-color);font-weight:600}
    .spc-log-record-head:not(button) {cursor:default;box-sizing:border-box}
    .spc-log-record {border:1px solid var(--divider-color);border-radius:8px;overflow:hidden}
    .spc-log-record-head {display:flex;align-items:center;gap:8px;width:100%;text-align:left;background:none;border:0;color:inherit;padding:10px;font:inherit;cursor:pointer}
    .spc-log-record-head>span {flex:1;overflow-wrap:anywhere;gap:3px}
    .spc-log-record small,.spc-logs>small {color:var(--secondary-text-color)}
    .spc-log-record dl {display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:5px;padding:0 10px 10px;margin:0;font-size:12px;overflow-wrap:anywhere}
    .spc-log-record dd {margin:0}
    .spc-log-pagination,.spc-log-progress {display:flex;gap:8px;align-items:center;justify-content:center}
    .spc-log-spinner {width:16px;height:16px;border:2px solid var(--divider-color);border-top-color:var(--primary-color);border-radius:50%;animation:spc-log-spin 1s linear infinite}
    @keyframes spc-log-spin {to {transform:rotate(360deg)}}
    @media(prefers-reduced-motion:reduce){.spc-log-spinner{animation:none}}
  </style>`;
};

SpcFlexCCard.prototype._preserveLogContent = function (previous, next) {
  return !!previous && !!next &&
    previous._spcLogState === next._spcLogState &&
    previous._spcLogMarkup === next._spcLogMarkup;
};

SpcFlexCCard.prototype._stopLogTimer = function () {
  if (this._logTimer != null) window.clearInterval(this._logTimer);
  this._logTimer = null;
};

SpcFlexCCard.prototype._syncLogTimer = function () {
  const tick = () => {
    const elapsed = this.querySelector("[data-spc-log-elapsed]");
    const pending = this._logState?.pending;
    if (!elapsed || !pending) { this._stopLogTimer(); return; }
    const value = Math.max(0, Math.floor((Date.now() - pending.started) / 1000)) + " s";
    if (elapsed.textContent !== value) elapsed.textContent = value;
  };
  if (!this.querySelector("[data-spc-log-elapsed]") || !this._logState?.pending) {
    this._stopLogTimer();
    return;
  }
  tick();
  if (this._logTimer == null) this._logTimer = window.setInterval(tick, 250);
};

const spcLogBoundControls = new WeakSet();
function spcLogBind(node, event, handler) {
  if (!node || spcLogBoundControls.has(node)) return;
  spcLogBoundControls.add(node);
  node.addEventListener(event, handler);
}

SpcFlexCCard.prototype._render = function () {
  const focused = this.querySelector("[data-spc-log-select]:focus");
  spcLogBaseRender.call(this);
  const state = this._logs();
  this._syncLogTimer();
  if (!state) return;
  this.querySelectorAll("[data-spc-log-select]").forEach((node) => {
    spcLogBind(node, "change", () => {
      const field = node.dataset.spcLogSelect;
      if (field === "kind") {state.kind = node.value; state.id = null; state.atp = null;}
      else {state[field] = Number(node.value); if (field === "id") state.atp = null;}
      state.page = 0; state.expanded.clear(); this._render();
    });
    if (focused && node !== focused && node.dataset.spcLogSelect === focused.dataset.spcLogSelect) node.focus({preventScroll:true});
  });
  spcLogBind(this.querySelector("[data-spc-log-read]"), "click", () => this._readPanelLog());
  this.querySelectorAll("[data-spc-log-page]").forEach((node) => spcLogBind(node, "click", () => {
    state.page += Number(node.dataset.spcLogPage); this._render();
  }));
  this.querySelectorAll("[data-spc-log-row]").forEach((node) => spcLogBind(node, "click", () => {
    const index = Number(node.dataset.spcLogRow);
    if (state.expanded.has(index)) state.expanded.delete(index); else state.expanded.add(index);
    this._render();
  }));
  this.querySelectorAll("[data-spc-log-kind]").forEach((node) => spcLogBind(node, "click", () => {
    if (state.pending || spcLogBusy.has(state.scope)) return;
    const kind = node.dataset.spcLogKind;
    const id = Number(node.dataset.spcLogId);
    const atp = node.dataset.spcLogAtp ? Number(node.dataset.spcLogAtp) : null;
    // Never silently fall back to another device if the shortcut is stale.
    if (!this._logOptions(kind).some((item) => item.id === id)) return;
    if (kind.startsWith("atp") && !this._logOptions("paths", id).some((item) => item.id === atp)) return;
    state.kind = kind; state.id = id; state.atp = atp;
    state.page = 0; state.expanded.clear(); this._activeTab = "logs";
    this._saveActiveTab("logs");
    this._readPanelLog(); this._render();
  }));
};
