import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const manifest = file => JSON.parse(readFileSync(new URL(file, import.meta.url), 'utf8'))

test('published clients resolve the same fundingkit versions as the checkout', () => {
  const pkg = manifest('../package.json')
  for (const directory of ['node', 'data']) {
    const dependency = manifest('../../' + directory + '/package.json')
    assert.equal(pkg.dependencies[dependency.name] ?? pkg.peerDependencies?.[dependency.name], dependency.version)
    assert.equal(pkg.devDependencies[dependency.name], 'file:../' + directory)
  }
})
