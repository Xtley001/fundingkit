/**
 * The published entry points (built dist/), not the source tree: an entry and an
 * exit on the fake venue leave every invariant intact. Run `npm run build` first.
 */
import { describe, it, expect, afterEach, vi } from 'vitest';
import { Wallet } from 'ethers';
// @ts-ignore built output has no source types in this project
import * as exec from '../dist/index.js';
// @ts-ignore built output has no source types in this project
import * as testing from '../dist/testing/index.js';

afterEach(() => { vi.unstubAllGlobals(); });

describe('fundingkit-exec package entry points', () => {
  it('exports the executor, the HL exchange and the testing kit separately', () => {
    for (const name of ['enterPosition', 'exitPosition', 'rotate', 'reconcileHedge', 'reducePosition',
      'HyperliquidExchange', 'FillRecorder', 'classifyHlOrderError', 'DEFAULT_EXEC_OPTIONS'])
      expect(exec).toHaveProperty(name);
    for (const name of ['FakeHyperliquid', 'checkInvariants', 'standardVenue', 'PRICE_PATHS'])
      expect(testing).toHaveProperty(name);
    expect(exec).not.toHaveProperty('FakeHyperliquid');
  });

  it('enters and exits a hedged ETH position on the fake venue with no invariant violations', async () => {
    const venue = testing.standardVenue();
    vi.stubGlobal('fetch', venue.fetch);
    exec.resetHyperliquidClient();
    const signer = Wallet.createRandom();
    const ex = new exec.HyperliquidExchange(signer.address, signer);
    const fast = { slippage: 0.02, makerTimeoutMs: 1, pollMs: 1, takerAttempts: 3, sleep: async () => {} };
    const entered = await exec.enterPosition(ex, { coin: 'ETH', sz: 0.5, hedge: true }, fast);
    expect(entered.status).toBe('entered');
    expect(venue.perpSzi('ETH')).toBeLessThan(0);
    expect(testing.checkInvariants(venue)).toEqual([]);
    const exited = await exec.exitPosition(ex, { coin: 'ETH', hedge: true }, fast);
    expect(exited.status).toBe('closed');
    expect(venue.perpSzi('ETH')).toBe(0);
    expect(testing.checkInvariants(venue)).toEqual([]);
  });
});
