import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

const source = await readFile("src/spc-flexc-i18n.js", "utf8");
const ctx = vm.createContext({ navigator: { language: "de-DE" }, window: {} });
vm.runInContext(source, ctx);
const dict = vm.runInContext("SPC_FLEXC_CARD_TRANSLATIONS", ctx);
const languages = ["de", "en", "fr", "it", "sv"];
assert.deepEqual(Object.keys(dict).sort(), languages);
const placeholders = (s) => [...s.matchAll(/\{(\w+)\}/g)].map(m => m[1]).sort();
for (const [lang, translations] of Object.entries(dict)) {
  assert.deepEqual(Object.keys(translations).sort(), Object.keys(dict.en).sort(), lang);
  for (const [key, value] of Object.entries(translations)) {
    assert.ok(typeof value === "string" && value.trim(), lang + ":" + key);
    assert.deepEqual(placeholders(value), placeholders(dict.en[key]), lang + ":" + key);
  }
}
assert.equal(vm.runInContext('spcFlexCLanguage({locale:{language:"de-AT"}})', ctx), "de");
assert.equal(vm.runInContext('spcFlexCLanguage({locale:{language:"xx"}})', ctx), "en");
assert.equal(vm.runInContext('spcFlexCTranslate(null, "zone.name", {id: 5})', ctx), "Meldergruppe 5");
const readTranslation = async lang => JSON.parse(await readFile("../custom_components/spc_flexc/translations/" + lang + ".json", "utf8"));
function flatten(obj, prefix = "", result = {}) {
  for (const [key, value] of Object.entries(obj)) {
    const path = prefix ? prefix + "." + key : key;
    if (typeof value === "string") result[path] = value;
    else flatten(value, path, result);
  }
  return result;
}
const en = flatten(await readTranslation("en"));
const de = flatten(await readTranslation("de"));
for (const language of languages) {
  const translations = flatten(await readTranslation(language));
  assert.deepEqual(Object.keys(translations).sort(), Object.keys(en).sort(), language);
  for (const [key, value] of Object.entries(translations)) {
    assert.ok(value.trim(), language + ":" + key);
    assert.deepEqual(placeholders(value), placeholders(en[key]), language + ":" + key);
  }
}
const strings = flatten(JSON.parse(await readFile("../custom_components/spc_flexc/strings.json", "utf8")));
assert.deepEqual(strings, en, "English source strings");
// Preserve the distinction between an isolated state and inhibition, and the
// terminology accepted in the initial native-speaker review.
assert.equal(dict.de["state.isolated"], "Abgeschaltet");
assert.equal(dict.de["panel_status.isolated"], "Abgeschaltet");
assert.equal(dict.de["state.inhibited"], "Gesperrt");
assert.equal(dict.de["state.not_isolated"], "Nicht isoliert");
assert.equal(dict.de["panel_status.ethernet_link"], "Ethernet-Verbindungsalarm");
assert.equal(dict.de["system.engineer_active"], "Konfigurationsmodus");
assert.equal(de["entity.binary_sensor.xbus_tamper_isolated.name"], "Sabotage abgeschaltet");
assert.ok(de["exceptions.area_not_ready_engineer.message"].includes("Konfigurationsmodus"));
// Keep the event history wording consistent with the Italian native-speaker review.
const it = flatten(await readTranslation("it"));
assert.equal(dict.it["logs.limit"], "Eventi");
assert.ok(dict.it["logs.limit_hint"].includes("voci visualizzate"));
assert.equal(it["services.get_log.fields.limit.name"], "Eventi");
assert.ok(it["services.get_log.description"].includes("voci restituite"));
console.log("All five integration and card locales, English source strings, keys and placeholders verified.");
