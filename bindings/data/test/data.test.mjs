import { test } from 'node:test'
import assert from 'node:assert/strict'
import {replay, read, symbols} from './replay.mjs'
for (const venue of Object.keys(symbols)) test(venue, async () => {
  const result = await replay(venue)
  for (const rows of Object.values(result)) assert.ok(rows.length && rows.every(r => r.symbol === symbols[venue]))
  const {recorder} = JSON.parse(read(venue+'.json'))
  if (recorder) assert.deepEqual(result.history.map(r=>[r.timestamp,r.rate,r.intervalMs]),recorder.map(r=>[r.timestamp,r.rate,r.intervalMs]))
})

test('Binance paginated windows over recorded settlements',async()=>{
  const {adapter}=await import('../dist/index.js')
  const {history}=JSON.parse(read('binance.json'))
  let seed=171
  function random(n){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed%n}
  for(let i=0;i<200;i++){
    const [start,end]=[1+random(history.length-1),1+random(history.length-1)].sort((a,b)=>a-b).map(i=>history[i].fundingTime)
    const limit=1+random(7)
    const api=adapter('binance',{request:async(path,body,q)=>history.filter(x=>x.fundingTime<=q.endTime).slice(-limit)})
    const rows=await api.history('BTCUSDT',start,end)
    assert.deepEqual(rows.map(x=>x.timestamp),history.map(x=>x.fundingTime).filter(t=>t>=start && t<end))
  }
})
