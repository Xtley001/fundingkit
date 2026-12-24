import { copyFileSync, readFileSync, writeFileSync } from 'node:fs';
const pkg = new URL('../bindings/wasm/pkg/', import.meta.url);
const manifest = new URL('package.json', pkg);
const data = JSON.parse(readFileSync(manifest, 'utf8'));
for (const name of ['llms.txt','llms-full.txt']) {
  copyFileSync(new URL('../' + name, import.meta.url), new URL(name, pkg));
  if (!data.files.includes(name)) data.files.push(name);
}
data.repository = 'github:Xtley001/fundingkit';
writeFileSync(manifest, JSON.stringify(data, null, 2) + '\n');
