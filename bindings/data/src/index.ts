import { normalize } from 'fundingkit'
import type { FundingRate, FuturesQuote } from 'fundingkit/schema'
import WebSocket, { createWebSocketStream } from 'ws'
import { setTimeout as delay } from 'node:timers/promises'

const COIN = "https://dapi.binance.com/dapi/v1/"
const LINEAR = "/fapi/v1/"
const HOUR = 3600000
const hosts = {
  hyperliquid: ['api.hyperliquid.xyz'], binance: ['fapi.binance.com'],
  bybit: ['api.bybit.com', 'api.bytick.com'], okx: ['www.okx.com'], dydx: ['indexer.dydx.trade']
}
export type Venue = keyof typeof hosts
type Wire = Record<string, any>
type Request = (path: string, body?: Wire, params?: Wire) => Promise<any>
type Keepalive = readonly [payload: string, ms: number]
type Frames = (url: string, subscription?: Wire, keepalive?: Keepalive) => AsyncIterable<Wire>
interface Options {request?: Request; clock?: () => number; frames?: Frames}

class AccessDenied extends Error {}

function transport(venue: Venue): Request {
  let preferred = 0
  return async (path, body, params) => {
    for (let attempt = 0; ; attempt++) {
      const url = new URL(path, 'https://' + hosts[venue][preferred])
      url.search = new URLSearchParams(params).toString()
      try {
        const r = await fetch(url, {method: body ? 'POST' : 'GET', body: JSON.stringify(body),
          headers: {'Content-Type':'application/json', 'User-Agent':'fundingkit/0.1'}, signal: AbortSignal.timeout(20000)})
        if (r.status === 403 || r.status === 451) throw new AccessDenied(venue + ' HTTP ' + r.status)
        if (!r.ok) throw Error(venue + ' HTTP ' + r.status)
        const x = await r.json() as Wire
        if (String(x.retCode ?? x.code ?? 0) !== '0') throw Error(venue + ': ' + JSON.stringify(x))
        return x
      } catch (error) {
        if (error instanceof AccessDenied || attempt >= 3) throw error
        preferred = (preferred + 1) % hosts[venue].length
        await delay(1000 * 2 ** attempt)
      }
    }
  }
}

/** Application-level keepalives each venue documents; idle sockets are closed otherwise
 * (OKX closes after 30 s with code 4004, recorded 2026-12-12). Binance and dYdX ping at the
 * protocol level, which `ws` answers. */
export const KEEPALIVE: Partial<Record<Venue, Keepalive>> = {
  okx: ['ping', 25000], bybit: [JSON.stringify({op: 'ping'}), 20000], hyperliquid: [JSON.stringify({method: 'ping'}), 50000]
}

/** Parsed JSON frames from one socket; non-JSON frames (OKX's bare "pong") are skipped. */
export async function* websocket(url: string, subscription?: Wire, keepalive?: Keepalive): AsyncGenerator<Wire> {
  const ws = new WebSocket(url, {handshakeTimeout: 20000})
  let timer: ReturnType<typeof setInterval> | undefined
  try {
    const stream = createWebSocketStream(ws, {objectMode: true})
    // Consumers start reading before the server can send its first frame.
    ws.once('open', () => {
      if (subscription) ws.send(JSON.stringify(subscription))
      if (keepalive) timer = setInterval(() => ws.send(keepalive[0]), keepalive[1])
    })
    for await (const raw of stream) {
      let frame: unknown
      try {frame = JSON.parse(raw.toString())} catch {continue}
      if (frame && typeof frame === 'object' && !Array.isArray(frame)) yield frame as Wire
    }
  } finally { clearInterval(timer); ws.terminate() }
}

function assets(v: Venue, s: string): [string,string] {
  if (v === 'hyperliquid') return [s.split(':').at(-1)!, 'USD']
  if (v === 'okx' || v === 'dydx') {
    const id = s.replace(/-SWAP$/, ''), i = id.lastIndexOf('-')
    return [id.slice(0,i), id.slice(i+1)]
  }
  if (v==='bybit' && s.endsWith('PERP')) return [s.slice(0,-4),'USDC']
  s=s.replace(/_PERP$/,'')
  const quote = ['USDT','USDC','USD1','USD','BTC','U'].find(q => s.endsWith(q))
  if (!quote) throw Error('Unknown contract quote: ' + s)
  return [s.slice(0,-quote.length), quote]
}

function number(x: unknown): number {
  if (x == null || x === '' || !Number.isFinite(Number(x))) throw Error('Invalid numeric funding field: '+x)
  return Number(x)
}

function row(venue: Venue, symbol: string, raw: unknown, interval: number, stamp: unknown,
             predicted: boolean, extras: Wire = {}): FundingRate {
  const [base,quote] = assets(venue,symbol)
  const rate = normalize(number(raw),'decimal',interval)
  const fields = Object.fromEntries(Object.entries(extras).filter(([,x]) => x != null && x !== '').map(([k,x])=>[k,number(x)]))
  return {venue,symbol,base,quote,rate:rate.value,intervalMs:rate.intervalMs,timestamp:number(stamp),predicted,...fields}
}

function category(s: string) {return s.endsWith('USD') ? 'inverse' : 'linear'}

export function adapter(v: Venue, options: Options = {}) {
  const get = options.request ?? transport(v), clock = options.clock ?? Date.now
  function current(s: string,x: Wire,interval?: number) {
    if (v === 'hyperliquid') return row(v,s,x.funding,HOUR,clock(),true,{markPrice:x.markPx,indexPrice:x.oraclePx,premium:x.premium})
    if (v === 'dydx') return row(v,s,x.nextFundingRate,HOUR,clock(),true,{indexPrice:x.oraclePrice})
    if (v === 'okx') return row(v,s,x.fundingRate,number(x.fundingTime)-number(x.prevFundingTime),x.ts,true,
      {nextFundingTime:x.fundingTime,premium:x.premium})
    if (v === 'bybit') return row(v,s,x.fundingRate,number(x.fundingIntervalHour)*HOUR,x.ts ?? clock(),true,
      {nextFundingTime:x.nextFundingTime,markPrice:x.markPrice,indexPrice:x.indexPrice})
    return row(v,s,x.lastFundingRate,interval!,x.time,true,{nextFundingTime:x.nextFundingTime,markPrice:x.markPrice,indexPrice:x.indexPrice})
  }

  async function currentRates(symbol?: string): Promise<FundingRate[]> {
    const params = symbol ? {symbol} : {}
    if (v === 'hyperliquid') {
      const names: string[] = symbol ? [symbol.includes(':')?symbol.split(':')[0]:''] :
        (await get('/info',{type:'perpDexs'})).map((d:Wire|null)=>d?.name ?? '')
      const rows: FundingRate[] = []
      for (const name of names) {
        const [meta,ctx]=await get('/info',{type:'metaAndAssetCtxs',...(name?{dex:name}:{})})
        if (meta.universe.length!==ctx.length) throw Error('Hyperliquid context count mismatch')
        for (const [i,m] of meta.universe.entries()) if(!m.isDelisted && (!symbol || symbol===m.name)) rows.push(current(m.name,ctx[i]))
      }
      return rows
    }
    if (v === 'dydx') {
      const {markets} = await get('/v4/perpetualMarkets',undefined,symbol ? {ticker:symbol}:{})
      return Object.values(markets as Record<string,Wire>).filter(x=>x.status==='ACTIVE').map(x=>current(x.ticker,x))
    }
    const result: FundingRate[] = []
    if (v === 'okx') {
      const symbols = symbol ? [symbol] : (await get('/api/v5/public/instruments',undefined,{instType:'SWAP'})).data.filter((m:Wire)=>m.state==='live').map((m:Wire)=>m.instId)
      for (const s of symbols) for (const x of (await get('/api/v5/public/funding-rate',undefined,{instId:s})).data) result.push(current(s,x))
      return result
    }
    if (v === 'bybit') {
      for (const cat of symbol ? [category(symbol)] : ['linear','inverse']) {
        const {result: tickers} = await get('/v5/market/tickers',undefined,{category:cat,...params})
        for (const x of tickers.list) if (x.fundingRate) result.push(current(x.symbol,x))
      }
      return result
    }
    for (const prefix of symbol ? [symbol.endsWith('_PERP')?COIN:LINEAR]:[LINEAR,COIN]) {
      const active=symbol?null:new Set((await get(prefix+'exchangeInfo')).symbols.filter((m:Wire)=>
        m.contractType==='PERPETUAL' && (m.contractStatus ?? m.status)==='TRADING').map((m:Wire)=>m.symbol))
      const prices=await get(prefix+'premiumIndex',undefined,params)
      const limits=new Map<string,number>((await get(prefix+'fundingInfo')).map((x:Wire)=>[x.symbol,number(x.fundingIntervalHours)*HOUR]))
      for(const x of Array.isArray(prices)?prices:[prices]) if(number(x.nextFundingTime)>0 && (!active || active.has(x.symbol)))
        result.push(current(x.symbol,x,limits.get(x.symbol) ?? 8*HOUR))
    }
    return result
  }

  async function history(symbol: string,start: number,end: number): Promise<FundingRate[]> {
    const rows = new Map<number,FundingRate>()
    if (start >= end) return []
    if (v === 'hyperliquid') {
      for (let cursor=start; cursor<end; cursor+=48*HOUR) {
        const page = await get('/info',{type:'fundingHistory',coin:symbol,startTime:cursor,endTime:Math.min(end,cursor+48*HOUR)-1})
        for (const x of page) if (start<=x.time && x.time<end) rows.set(x.time,row(v,symbol,x.fundingRate,HOUR,x.time,false,{premium:x.premium}))
      }
    } else {
      const items = new Map<number,Wire>()
      // Page backwards from `cursor` (inclusive) until a row older than `floor`;
      // true when the venue ran out of rows, i.e. its first settlement was reached.
      const back = async (cursor: number, floor: number): Promise<boolean> => {
        for (;;) {
          let page: Wire[]
          if (v==='binance') page=await get((symbol.endsWith('_PERP')?COIN:LINEAR)+'fundingRate',undefined,{symbol,endTime:cursor,limit:100})
          else if (v==='bybit') page=(await get('/v5/market/funding/history',undefined,{category:category(symbol),symbol,endTime:cursor,limit:200})).result.list
          else if (v==='okx') page=(await get('/api/v5/public/funding-rate-history',undefined,{instId:symbol,after:cursor+1,limit:100})).data
          else page=(await get('/v4/historicalFunding/'+encodeURIComponent(symbol),undefined,{effectiveBeforeOrAt:new Date(cursor).toISOString(),limit:100})).historicalFunding
          if (!page.length) return true
          let oldest=Infinity
          for (const x of page) {
            const t=number(v==='dydx'?Date.parse(x.effectiveAt):v==='bybit'?x.fundingRateTimestamp:x.fundingTime)
            items.set(t,x)
            oldest=Math.min(t,oldest)
          }
          if (oldest<floor) return false
          if (oldest>cursor) throw Error('Funding history cursor stalled')
          cursor=oldest-1
        }
      }
      const listed=await back(end-1,start)
      if (listed && items.size===1) {
        const [first]=items.keys()
        // A window ending just after the first-ever settlement holds no spacing to infer
        // from; fetch the two days after it to find the next settlement.
        if (start<=first) await back(first+48*HOUR,first+1)
      }
      const times=[...items.keys()].sort((a,b)=>a-b)
      for (const [i,t] of times.entries()) {
        if (!(start<=t && t<end)) continue
        const x=items.get(t)!
        if (v==='dydx') {rows.set(t,row(v,symbol,x.rate,HOUR,t,false,{indexPrice:x.price}));continue}
        // Settlement payloads carry no interval: infer it from the spacing to the prior
        // settlement. Only the venue's first-ever settlement has none and takes the next one.
        const gap=i ? t-times[i-1] : times.length>1 ? times[1]-t : undefined
        if (gap===undefined) throw Error('One settlement at '+t+': cannot infer its interval')
        rows.set(t,row(v,symbol,v==='okx'?x.realizedRate:x.fundingRate,Math.round(gap/60000)*60000,t,false,{markPrice:x.markPrice}))
      }
    }
    return [...rows.values()].sort((a,b)=>a.timestamp-b.timestamp)
  }

  async function* stream(s: string): AsyncGenerator<FundingRate> {
    const [urls,sub] = subscription(v,s)
    let attempt=0
    for (;;) {
      const state: Wire = {}
      let interval=HOUR
      if(v==='binance') {
        try {interval=(await currentRates(s))[0].intervalMs}
        catch(error) {
          if (!(error instanceof TypeError || error instanceof DOMException)) throw error
          await delay(Math.min(30000,1000*2**Math.min(5,attempt++)))
          continue
        }
      }
      const frames=(options.frames ?? websocket)(urls[attempt%urls.length],sub,KEEPALIVE[v])[Symbol.asyncIterator]()
      try {
        for (;;) {
          let next
          try {next=await frames.next()} catch {break}
          if (next.done) break
          const m=next.value
          if (m.success===false || m.event==='error' || m.type==='error') throw Error(JSON.stringify(m))
          let result
          if (v==='binance' && m.e==='markPriceUpdate') result=row(v,s,m.r,interval,m.E,true,{nextFundingTime:m.T,markPrice:m.p,indexPrice:m.i})
          if (v==='hyperliquid' && m.channel==='activeAssetCtx') result=current(s,m.data.ctx)
          if (v==='okx' && m.data) result=current(s,m.data[0])
          if (v==='bybit' && m.data) result=current(s,{...Object.assign(state,m.data),ts:m.ts})
          if (v==='dydx' && m.contents) {
            const update=(m.contents.markets ?? m.contents.trading)?.[s], price=m.contents.oraclePrices?.[s]
            Object.assign(state,update,price)
            // `trading` updates mostly carry 24h stats; emit only when a mapped field arrives.
            const changed=update?.nextFundingRate!=null || update?.oraclePrice!=null || price
            if (changed && state.nextFundingRate!=null && state.oraclePrice!=null) result=current(s,state)
          }
          if (result) {attempt=0;yield result}
        }
      } finally {await frames.return?.()}
      await delay(Math.min(30000,1000*2**Math.min(5,attempt++)))
    }
  }
  /** Dated (expiring) futures with their spot index, for the carry curve. Binance: USD-M and
   * COIN-M quarterlies (current and next quarter). OKX: every live FUTURES contract except the
   * five-year "_XPERP" families (whether they pay funding is unverified). `base` (e.g. 'BTC')
   * keeps one underlying. Sorted by expiry, then symbol; other venues throw. */
  async function futures(base?: string): Promise<FuturesQuote[]> {
    const quotes: FuturesQuote[] = []
    const add = (symbol: string, b: string, quote: string, expiry: unknown, price: unknown, index: unknown,
                 stamp: unknown, inverse: boolean) => {
      if (base === undefined || b === base)
        quotes.push({venue: v, symbol, base: b, quote, expiry: number(expiry), price: number(price),
          indexPrice: number(index), timestamp: number(stamp), inverse})
    }
    if (v === 'binance') {
      for (const prefix of [LINEAR, COIN]) {
        const contracts = new Map<string, Wire>()
        for (const m of (await get(prefix + 'exchangeInfo')).symbols)
          if (['CURRENT_QUARTER','NEXT_QUARTER'].includes(m.contractType) && (m.contractStatus ?? m.status) === 'TRADING')
            contracts.set(m.symbol, m)
        for (const x of await get(prefix + 'premiumIndex')) {
          const m = contracts.get(x.symbol)
          if (m) add(x.symbol, m.baseAsset, m.quoteAsset, m.deliveryDate, x.markPrice, x.indexPrice, x.time, prefix === COIN)
        }
      }
    } else if (v === 'okx') {
      // `uly` is the spot index the contract delivers against (BTC-USD for inverse and _UM linear).
      const live = (await get('/api/v5/public/instruments', undefined, {instType: 'FUTURES'})).data
        .filter((m: Wire) => m.state === 'live' && !m.instFamily.endsWith('_XPERP'))
      const marks = new Map<string, Wire>((await get('/api/v5/public/mark-price', undefined, {instType: 'FUTURES'})).data
        .map((x: Wire) => [x.instId, x]))
      const index = new Map<string, string>()
      const currencies = [...new Set<string>(live.map((m: Wire) => m.uly.slice(m.uly.lastIndexOf('-') + 1)))].sort()
      for (const quoteCcy of currencies)
        for (const x of (await get('/api/v5/market/index-tickers', undefined, {quoteCcy})).data) index.set(x.instId, x.idxPx)
      for (const m of live) {
        const mark = marks.get(m.instId)
        if (!mark || !index.has(m.uly)) continue
        const i = m.uly.lastIndexOf('-')
        add(m.instId, m.uly.slice(0, i), m.uly.slice(i + 1), m.expTime, mark.markPx, index.get(m.uly), mark.ts,
          m.ctType === 'inverse')
      }
    } else throw Error(v + ' lists no dated futures')
    return quotes.sort((a, b) => a.expiry - b.expiry || (a.symbol < b.symbol ? -1 : a.symbol > b.symbol ? 1 : 0))
  }
  return {currentRates,history,stream,futures}
}

function subscription(v:Venue,s:string): [string[],Wire?] {
  switch (v) {
    case 'hyperliquid': return [['wss://api.hyperliquid.xyz/ws'],{method:'subscribe',subscription:{type:'activeAssetCtx',coin:s}}]
    case 'binance': return [[(s.endsWith('_PERP')?'wss://dstream.binance.com/ws/':'wss://fstream.binance.com/market/ws/')+s.toLowerCase()+'@markPrice@1s']]
    case 'okx': return [['wss://ws.okx.com/ws/v5/public'],{op:'subscribe',args:[{channel:'funding-rate',instId:s}]}]
    case 'bybit': return [['bybit.com','bytick.com'].map(host=>'wss://stream.'+host+'/v5/public/'+category(s)),{op:'subscribe',args:['tickers.'+s]}]
    case 'dydx': return [['wss://indexer.dydx.trade/v4/ws'],{type:'subscribe',channel:'v4_markets'}]
  }
}
export const hyperliquid=adapter('hyperliquid'), binance=adapter('binance'), bybit=adapter('bybit'), okx=adapter('okx'), dydx=adapter('dydx')

export {fromCcxt} from './ccxt.js'
