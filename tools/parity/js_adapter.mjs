// JS parity adapter for the Node (napi-rs) and WASM (wasm-bindgen) packages.
// usage: node js_adapter.mjs <node|wasm> <cases.json>
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const [runtime, path] = process.argv.slice(2);
const lib =
  runtime === "node" ? require("../../bindings/node/index.js")
  : runtime === "wasm" ? require("../../bindings/wasm/pkg/fundingkit_wasm.js")
  : (() => { throw new Error(`unknown runtime ${runtime}`); })();

const number = (v) => (typeof v === "string" ? Number(v) : v);
const out = {};
for (const c of JSON.parse(readFileSync(path, "utf8")).cases) {
  try {
    const r = lib.toInterval(new lib.Rate(number(c.rate.value), c.rate.interval), c.target);
    out[c.id] = { value: Object.is(r.value, -0) ? "-0.0" : String(r.value), intervalMs: r.intervalMs };
  } catch (e) {
    const m = /^([a-z_]+): /.exec(String(e?.message ?? e));
    out[c.id] = { error: m ? m[1] : `unrecognized: ${e}` };
  }
}
process.stdout.write(JSON.stringify(out));
