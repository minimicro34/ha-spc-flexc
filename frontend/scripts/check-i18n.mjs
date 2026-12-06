import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

const source = await readFile("src/spc-flexc-i18n.js", "utf8");
const ctx = vm.createContext({ navigator: { language: "de-DE" }, window: {} });
vm.runInContext(source, ctx);
const dict = vm.runInContext("SPC_FLEXC_CARD_TRANSLATIONS", ctx);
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
assert.deepEqual(Object.keys(de).sort(), Object.keys(en).sort());
for (const [key, value] of Object.entries(de)) {
  assert.ok(value.trim(), key);
  assert.deepEqual(placeholders(value), placeholders(en[key]), key);
}
console.log("German locale, translation keys and placeholders verified.");
