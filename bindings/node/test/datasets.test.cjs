const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const { join } = require("node:path");
const { tmpdir } = require("node:os");
const { createHash } = require("node:crypto");

test("reads recorder parquet and rejects a changed local partition and manifest", async (t) => {
  const tmp = await fs.mkdtemp(join(tmpdir(), "fk-parquet-"));
  t.after(() => fs.rm(tmp, { recursive: true, force: true }));
  const source = join(tmp, "source");
  await fs.cp(join(__dirname, "../../../fixtures/datasets"), source, {
    recursive: true,
  });
  const manifestSha256 = createHash("sha256")
    .update(await fs.readFile(join(source, "manifest.json")))
    .digest("hex");
  const options = {
    source,
    manifestSha256,
    cache: join(tmp, "cache"),
    start: 1796889600001,
    end: 1796947200000,
  };
  const { datasets } = require("fundingkit");
  const rows = await datasets.load("binance", "BTC", options);
  assert.deepEqual(
    rows.map((x) => [x.timestamp, x.rate]),
    [
      [1796889600001, 3.093e-5],
      [1796918400001, -1.01e-6],
    ],
  );
  const path = join(source, "binance/2026-12.parquet"),
    bytes = await fs.readFile(path);
  bytes[10] ^= 1;
  await fs.writeFile(path, bytes);
  await assert.rejects(datasets.load("binance", "BTC", options), /SHA-256/);
  await fs.writeFile(join(source, "manifest.json"), "{}");
  await assert.rejects(datasets.load("binance", "BTC", options), /SHA-256/);
});
