"""Python parity adapter: run cases through the installed `fundingkit` wheel."""

import json
import sys

import fundingkit as fk


def number(v):
    return float(v) if isinstance(v, str) else v


def main(path: str) -> None:
    cases = json.load(open(path, encoding="utf-8"))["cases"]
    out = {}
    for c in cases:
        try:
            r = fk.to_interval(fk.Rate(number(c["rate"]["value"]), c["rate"]["interval"]), c["target"])
            out[c["id"]] = {"value": repr(r.value), "intervalMs": r.interval_ms}
        except fk.FundingkitError as e:
            out[c["id"]] = {"error": e.code}
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    main(sys.argv[1])
