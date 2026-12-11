"""Run recorded / seeded venue cases against the installed Python package."""
import json
import struct
import sys
from pathlib import Path

from fundingkit import _native as lib

out = []
for c in json.loads(Path(sys.argv[1]).read_bytes()):
    params = [float(c["multiplier"]), float(c.get("damper", ".0005"))] if c["venue"] == "hyperliquid" else []
    terms = lib.FundingTerms(c["interval"], float(c["interest"]), float(c["floor"]), float(c["cap"]), *params)
    venue = getattr(lib.venues, c["venue"])
    rate = (venue.predict_next(list(map(float, c["samples"])), 0, c["now"], terms)
            if c["predict"] else venue.funding_rate(float(c["samples"][0]), terms))
    out.append(struct.pack(">d", rate.value).hex() + "/" + str(rate.interval_ms))
print(json.dumps(out))
