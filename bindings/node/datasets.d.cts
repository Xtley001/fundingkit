import type { FundingRate } from "./schema.js";
export function load(
  venue: string,
  symbol: string,
  options?: {
    start?: number;
    end?: number;
    source?: string;
    manifestSha256?: string;
    cache?: string;
  },
): Promise<FundingRate[]>;
