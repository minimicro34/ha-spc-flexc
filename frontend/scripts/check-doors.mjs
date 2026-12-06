import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

const bundle = await readFile(new URL("../../custom_components/spc_flexc/www/ha-spc-flexc-card.js", import.meta.url), "utf8");
const registry = new Map();
const context = vm.createContext({
  HTMLElement: class {},
  customElements: { get: key => registry.get(key), define: (key, value) => registry.set(key, value) },
  window: {},
  navigator: { language: "en" },
  console: { info() {}, warn() {} },
});
vm.runInContext(bundle, context);
const card = Object.create(registry.get("spc-flexc-card").prototype);
card._config = { show_controls: true };
card._t = key => key;
card._doorAreasLabel = () => "Area";
card._logShortcut = () => "ACCESS_SHORTCUT";
const actions = ["open_momentarily", "open_permanently", "set_normal", "lock"];
const buttons = Object.fromEntries(actions.map(action => [action, "button.test_" + action]));
card._hass = { states: Object.fromEntries(actions.map(action => [buttons[action], { state: action === "lock" ? "unavailable" : "unknown" }])) };
card._getDoors = () => [{ id: 1, name: "Garage", status: 0, mode: 0, dpsInput: 1, drsInput: 2, buttons, contact: { state: "on" }, exitButton: { state: "off" }, lastAccess: { state: "3000", attributes: { user_display_name: "Test alias" } } }];
const html = card._renderDoors();
for (const action of actions) assert.ok(html.includes('data-door-entity="' + buttons[action] + '"'), action);
for (const marker of ["door.contact", "door.exit", "door.last_access", "Test alias", "door.dps", "door.drs", "ACCESS_SHORTCUT", "state.normal"]) assert.ok(html.includes(marker), marker);
assert.ok(/disabled\s+data-door-entity="button.test_lock"/.test(html));
assert.ok(!html.includes("door.supervision_note"));
card._config.show_controls = false;
assert.ok(!card._renderDoors().includes("data-door-entity"));
card._getDoors = () => [];
assert.ok(card._renderDoors().includes("door.none"));
console.log("Bundled door renderer regression checks passed");
