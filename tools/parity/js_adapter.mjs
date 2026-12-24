// JS parity adapter for the Node (napi-rs) and WASM (wasm-bindgen) packages.
// usage: node js_adapter.mjs <node|wasm> <cases.json>
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const dispatch = require("./js_dispatch.cjs");
const [runtime, path] = process.argv.slice(2);
const packed = process.env.FUNDINGKIT_PACKED_MODULES;
const lib =
  runtime === "node" ? require(packed ? packed + "/fundingkit/index.js" : "../../bindings/node/index.js")
  : runtime === "wasm" ? require(packed ? packed + "/fundingkit-wasm/fundingkit_wasm.js" : "../../bindings/wasm/pkg/fundingkit_wasm.js")
  : (() => { throw new Error(`unknown runtime ${runtime}`); })();

const run = dispatch(lib);
const out = {};
for (const c of JSON.parse(readFileSync(path, "utf8")).cases) out[c.id] = run(c.fn, c.args);
process.stdout.write(JSON.stringify(out));
