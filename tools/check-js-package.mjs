import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";

// npm scripts provide the actual CLI path, including on Windows.
const cli = process.env.npm_execpath;
const [directory, ...required] = process.argv.slice(2);
const [pack] = JSON.parse(execFileSync(process.execPath,
  [cli, "pack", "--dry-run", "--json"], { cwd: directory, encoding: "utf8" }));
const names = new Set(pack.files.map(file => file.path));
for (const file of required) {
  assert.ok(names.has(file), `Missing ${file} in ${directory} tarball`);
}
const normalize = path => readFileSync(path, "utf8").replaceAll("\r\n", "\n").trimEnd();
const licenses = ["LICENSE-MIT", "LICENSE-APACHE"];
const expected = file => normalize(new URL("../" + file, import.meta.url));
if (required.includes("index.js")) {
  for (const file of licenses) {
    assert.ok(names.has(file), `Missing ${file} in native package`);
    assert.equal(normalize(join(directory, file)), expected(file));
  }
  assert.ok([...names].some(name => name.endsWith(".node")), "Missing native addon");
} else {
  assert.ok(names.has("LICENSE"), "Missing WASM license");
  assert.equal(normalize(join(directory, "LICENSE")), licenses.map(expected).join("\n\n"));
}
