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

test("reads a release URL once, then from the verified cache", async (t) => {
  const http = require("node:http");
  const { execFileSync } = require("node:child_process");
  const tmp = await fs.mkdtemp(join(tmpdir(), "fk-release-"));
  t.after(() => fs.rm(tmp, { recursive: true, force: true }));
  const release = join(tmp, "release"),
    root = join(__dirname, "../../..");
  // Flat release assets, as tools/recorder/manifest.py --release-dir stages them.
  const manifestSha256 = execFileSync(
    process.env.PYTHON ?? (process.platform === "win32" ? "python" : "python3"),
    ["tools/recorder/manifest.py", "fixtures/datasets", "--release-dir", release],
    { cwd: root, encoding: "utf8" },
  ).trim();
  const served = [];
  const server = http.createServer(async (req, res) => {
    served.push(req.url);
    try {
      res.end(await fs.readFile(join(release, req.url.slice(1))));
    } catch {
      res.statusCode = 404;
      res.end();
    }
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  t.after(() => new Promise((r) => server.close(r)));
  const options = {
    source: "http://127.0.0.1:" + server.address().port + "/",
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
  assert.deepEqual(served.sort(), ["/binance-2026-12.parquet", "/manifest.json"]);
  await fs.rm(release, { recursive: true });
  assert.deepEqual(await datasets.load("binance", "BTC", options), rows);
  assert.equal(served.length, 2);
  const partition = createHash("sha256")
    .update(await fs.readFile(join(root, "fixtures/datasets/binance/2026-12.parquet")))
    .digest("hex");
  const cached = join(options.cache, partition);
  await fs.writeFile(cached, (await fs.readFile(cached)).subarray(1));
  await assert.rejects(datasets.load("binance", "BTC", options), /SHA-256/);
});
