import { test } from 'node:test'
import assert from 'node:assert/strict'
import {replay, read, symbols} from './replay.mjs'
for (const venue of Object.keys(symbols)) test(venue, async () => {
  const result = await replay(venue)
  for (const rows of Object.values(result)) assert.ok(rows.length && rows.every(r => r.symbol === symbols[venue]))
  const {recorder} = JSON.parse(read(venue+'.json'))
  if (recorder) assert.deepEqual(result.history.map(r=>[r.timestamp,r.rate,r.intervalMs]),recorder.map(r=>[r.timestamp,r.rate,r.intervalMs]))
})
