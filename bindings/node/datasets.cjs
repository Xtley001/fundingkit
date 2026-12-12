const { createHash, randomUUID } = require("node:crypto");
const { createReadStream, createWriteStream } = require("node:fs");
const fs = require("node:fs/promises");
const { join } = require("node:path");
const { homedir } = require("node:os");
const { pipeline } = require("node:stream/promises");
const { Transform } = require("node:stream");

async function verified(source, asset, pin, cache) {
  if (!/^[a-f0-9]{64}$/.test(pin)) throw Error("Invalid SHA-256 pin");
  const target = join(cache, pin),
    temporary = join(cache, randomUUID());
  let input;
  if (/^https?:\/\//.test(source)) {
    try {
      await fs.access(target);
      input = createReadStream(target);
    } catch (err) {
      if (err.code !== "ENOENT") throw err;
      const response = await fetch(source.replace(/\/$/, "") + "/" + asset, {
        signal: AbortSignal.timeout(120000),
      });
      if (!response.ok) throw Error(asset + " HTTP " + response.status);
      input = response.body;
    }
  } else input = createReadStream(join(source, asset));
  const hash = createHash("sha256");
  try {
    await pipeline(
      input,
      new Transform({
        transform(chunk, enc, cb) {
          hash.update(chunk);
          cb(null, chunk);
        },
      }),
      createWriteStream(temporary, { flags: "wx" }),
    );
    if (hash.digest("hex") !== pin)
      throw Error("SHA-256 mismatch for " + asset);
    await fs.rename(temporary, target);
    return target;
  } finally {
    await fs.rm(temporary, { force: true });
  }
}

const month = (t) => new Date(t).toISOString().slice(0, 7);
async function load(
  venue,
  symbol,
  {
    start,
    end,
    source = process.env.FUNDINGKIT_DATASET_SOURCE,
    manifestSha256 = process.env.FUNDINGKIT_MANIFEST_SHA256,
    cache = process.env.FUNDINGKIT_DATASET_CACHE ??
      join(homedir(), ".cache", "fundingkit"),
  } = {},
) {
  if (!source || !manifestSha256)
    throw Error(
      "Supply source and manifestSha256 for a pinned recorder release",
    );
  await fs.mkdir(cache, { recursive: true });
  const manifest = JSON.parse(
    await fs.readFile(
      await verified(source, "manifest.json", manifestSha256, cache),
    ),
  );
  if (manifest.version !== 1) throw Error("Unknown dataset manifest version");
  const { asyncBufferFromFile, parquetMetadataAsync, parquetReadObjects } =
    await import("hyparquet");
  const result = [];
  for (const [key, part] of Object.entries(manifest.partitions)) {
    const match = /^([a-z0-9_-]+)\/(\d{4}-(?:0[1-9]|1[0-2]))\.parquet$/.exec(
      key,
    );
    if (!match || ![key, key.replace("/", "-")].includes(part.asset))
      throw Error("Invalid partition path " + key);
    if (
      match[1] !== venue ||
      (start != null && match[2] < month(start)) ||
      (end != null && match[2] > month(end - 1))
    )
      continue;
    const path = await verified(source, part.asset, part.sha256, cache);
    const file = await asyncBufferFromFile(path);
    const metadata = await parquetMetadataAsync(file);
    let rowStart = 0;
    for (const group of metadata.row_groups) {
      const rowEnd = rowStart + Number(group.num_rows);
      const rows = await parquetReadObjects({
        file,
        metadata,
        rowStart,
        rowEnd,
      });
      for (const x of rows) {
        if (x.venue !== venue || (x.base !== symbol && x.symbol !== symbol))
          continue;
        if (
          (start != null && x.timestamp < start) ||
          (end != null && x.timestamp >= end)
        )
          continue;
        result.push(
          Object.fromEntries(
            Object.entries(x)
              .filter(([, v]) => v != null)
              .map(([k, v]) => [k, typeof v === "bigint" ? Number(v) : v]),
          ),
        );
      }
      rowStart = rowEnd;
    }
  }
  return result.sort(
    (a, b) =>
      a.timestamp - b.timestamp ||
      a.symbol.localeCompare(b.symbol) ||
      Number(a.predicted) - Number(b.predicted),
  );
}
module.exports = { load };
