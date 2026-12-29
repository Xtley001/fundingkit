use fundingkit::backtest::{backtest_json, EquityPoint, Ledger};
use fundingkit::pnl::{
    attribute, attribute_ledger, cagr, equity_curve, max_drawdown, pnl_json, sharpe, Flow,
    HedgedPosition, Leg,
};
use fundingkit::ErrorCode;

const MONTH: &str = include_str!("../../../fixtures/raw/binance/2026-11/BTCUSDT-replay.json");

fn leg(quantity: f64, fills: (f64, f64), refs: (f64, f64)) -> Leg {
    Leg {
        quantity,
        entry_price: fills.0,
        exit_price: fills.1,
        entry_reference: Some(refs.0),
        exit_reference: Some(refs.1),
    }
}

/// Worked by hand in docs comment of `pnl::attribute`: long 2 spot, short 1.5 perp.
fn worked() -> HedgedPosition {
    HedgedPosition {
        perp: leg(-1.5, (100.75, 110.25), (101.0, 110.0)),
        hedge: leg(2.0, (100.5, 109.5), (100.0, 110.0)),
        funding: 3.0,
        fees: 1.25,
    }
}

#[test]
fn hand_worked_example() {
    let a = attribute(&worked()).unwrap();
    // Matched 1.5: basis 1.5 × ((110 − 100) − (110 − 101)) = 1.5.
    assert_eq!(a.basis, 1.5);
    // Unmatched 0.5 spot × +10 = 5; the perp is fully matched.
    assert_eq!(a.price_hedge, 5.0);
    assert_eq!(a.price_perp, 0.0);
    // Spot: 2 × ((109.5 − 110) − (100.5 − 100)) = −2; perp: −1.5 × (0.25 + 0.25) = −0.75.
    assert_eq!(a.slippage, -2.75);
    assert_eq!(a.fees, -1.25);
    assert_eq!(a.funding, 3.0);
    // Cash: 2 × 9 − 1.5 × 9.5 + 3 − 1.25 = 5.5.
    assert_eq!(a.total, 5.5);
    let parts = a.funding + a.fees + a.basis + a.price_perp + a.price_hedge + a.slippage;
    assert_eq!(parts.to_bits(), a.total.to_bits());
}

#[test]
fn same_direction_legs_have_no_basis() {
    let p = HedgedPosition {
        perp: leg(1.0, (10.0, 12.0), (10.0, 12.0)),
        hedge: leg(1.0, (10.0, 11.0), (10.0, 11.0)),
        funding: 0.0,
        fees: 0.0,
    };
    let a = attribute(&p).unwrap();
    assert_eq!((a.basis, a.price_perp, a.price_hedge), (0.0, 2.0, 1.0));
}

#[test]
fn matching_handles_small_and_zero_quantities() {
    let tiny = 1e-200;
    for (perp, hedge, basis, price_perp, price_hedge) in [
        (-tiny, tiny, tiny, 0.0, 0.0),
        (2.0, -1.0, -1.0, 1.0, 0.0),
        (-1.0, -1.0, 0.0, -1.0, -2.0),
        (0.0, -1.0, 0.0, 0.0, -2.0),
        (1.0, -0.0, 0.0, 1.0, 0.0),
    ] {
        let p = HedgedPosition {
            perp: leg(perp, (1.0, 2.0), (1.0, 2.0)),
            hedge: leg(hedge, (1.0, 3.0), (1.0, 3.0)),
            funding: 0.0,
            fees: 0.0,
        };
        let a = attribute(&p).unwrap();
        assert_eq!(
            (a.basis, a.price_perp, a.price_hedge),
            (basis, price_perp, price_hedge)
        );
    }
}

#[test]
fn reference_defaults_to_fill() {
    let mut p = worked();
    p.perp.entry_reference = None;
    p.perp.exit_reference = None;
    p.hedge.entry_reference = None;
    p.hedge.exit_reference = None;
    let a = attribute(&p).unwrap();
    assert_eq!(a.slippage, 0.0);
    assert_eq!(a.total, 5.5);
}

#[test]
fn rejects_bad_inputs() {
    for bad in [f64::NAN, f64::INFINITY, 0.0, -1.0] {
        let mut p = worked();
        p.hedge.entry_price = bad;
        assert_eq!(
            attribute(&p).unwrap_err().code(),
            ErrorCode::InvalidArgument
        );
    }
    let mut p = worked();
    p.funding = f64::NAN;
    assert_eq!(
        attribute(&p).unwrap_err().code(),
        ErrorCode::InvalidArgument
    );
    let mut p = worked();
    p.perp.quantity = f64::INFINITY;
    assert_eq!(
        attribute(&p).unwrap_err().code(),
        ErrorCode::InvalidArgument
    );
}

#[test]
fn november_ledger_reproduces_its_totals() {
    let canonical = backtest_json(MONTH).unwrap();
    let ledger: Ledger = serde_json::from_str(&canonical).unwrap();
    let out = attribute_ledger(&ledger).unwrap();
    assert_eq!(out.positions.len(), 1);
    let p = &ledger.positions[0];
    for a in [&out.positions[0], &out.total] {
        assert_eq!(a.funding.to_bits(), p.funding.to_bits());
        assert_eq!(a.fees.to_bits(), p.fees.to_bits());
        assert_eq!(a.basis.to_bits(), p.basis.to_bits());
        assert_eq!(a.total.to_bits(), p.net.to_bits());
        assert_eq!((a.price_perp, a.price_hedge, a.slippage), (0.0, 0.0, 0.0));
    }
    // And the recorded decimal totals from L4 (fixtures/golden/backtest/november.json).
    let micros = |x: f64| (x * 1e6).round() as i64;
    assert_eq!(micros(out.total.funding), micros(23.419535878361));
    assert_eq!(micros(out.total.fees), micros(-233.857450932745));
    assert_eq!(micros(out.total.basis), micros(-13.82949883));
    assert_eq!(micros(out.total.total), micros(-224.267413884384));
}

fn curve(values: &[(i64, f64)]) -> Vec<EquityPoint> {
    values
        .iter()
        .map(|&(timestamp, equity)| EquityPoint { timestamp, equity })
        .collect()
}

const DAY: i64 = 86_400_000;

#[test]
fn equity_curve_accumulates_flows() {
    let flows = [
        Flow {
            timestamp: 0,
            amount: 10.0,
        },
        Flow {
            timestamp: DAY,
            amount: -5.0,
        },
        Flow {
            timestamp: DAY,
            amount: 1.0,
        },
    ];
    let c = equity_curve(100.0, 0, &flows).unwrap();
    let got: Vec<_> = c.iter().map(|p| (p.timestamp, p.equity)).collect();
    assert_eq!(got, vec![(0, 110.0), (DAY, 106.0)]);
    let unsorted = [flows[1].clone(), flows[0].clone()];
    assert!(equity_curve(100.0, 0, &unsorted).is_err());
    assert!(equity_curve(100.0, DAY + 1, &flows).is_err());
}

#[test]
fn sharpe_accepts_ties_but_rejects_a_backward_step() {
    // Returns 1, 0, 0, 0 have mean 1/4 and sample standard deviation 1/2.
    let mut c = curve(&[(0, 1.0), (1, 2.0), (1, 2.0), (3, 2.0), (4, 2.0)]);
    let ratio = sharpe(&c, 1.0).unwrap().unwrap();
    assert!((ratio - 0.5).abs() < 1e-14);
    c[4].timestamp = 2;
    assert!(sharpe(&c, 1.0).is_err());
}

#[test]
fn metric_conventions() {
    // CAGR, ACT/365: doubling over exactly 730 days is √2 − 1.
    let c = curve(&[(0, 100.0), (730 * DAY, 200.0)]);
    let g = cagr(&c).unwrap().unwrap();
    assert!((g - (2f64.sqrt() - 1.0)).abs() < 1e-15, "{g}");
    assert_eq!(cagr(&curve(&[(0, 100.0)])).unwrap(), None);
    // Returns +10%, −10%: mean 0 → Sharpe 0.
    let c = curve(&[(0, 100.0), (DAY, 110.0), (2 * DAY, 99.0)]);
    assert!(sharpe(&c, 365.0).unwrap().unwrap().abs() < 1e-12);
    // Returns 0.1, 0.0 (sample sd √0.005): mean 0.05 / 0.0707… × √365.
    let c = curve(&[(0, 100.0), (DAY, 110.0), (2 * DAY, 110.0)]);
    let s = sharpe(&c, 365.0).unwrap().unwrap();
    let want = 0.05 / 0.005f64.sqrt() * 365f64.sqrt();
    assert!((s - want).abs() < 1e-12 * want, "{s} vs {want}");
    // Flat equity: no Sharpe.
    assert_eq!(
        sharpe(&curve(&[(0, 1.0), (1, 1.0), (2, 1.0)]), 365.0).unwrap(),
        None
    );
    // Max drawdown on equity, as a fraction of the running peak.
    let c = curve(&[(0, 100.0), (1, 120.0), (2, 90.0), (3, 130.0), (4, 117.0)]);
    assert_eq!(max_drawdown(&c).unwrap(), 0.25);
    assert!(max_drawdown(&[]).is_err());
    assert!(sharpe(&c, 0.0).is_err());
    assert!(cagr(&curve(&[(0, 100.0), (DAY, 0.0)])).is_err());
}

#[test]
fn json_entry_point_matches_native() {
    let canonical = backtest_json(MONTH).unwrap();
    let out = pnl_json("attribute_ledger", &canonical).unwrap();
    let v: serde_json::Value = serde_json::from_str(&out).unwrap();
    assert_eq!(v["total"]["total"].as_f64().unwrap(), -224.26741388438802); // canonical.json "net"
    let worked = r#"{"perp":{"quantity":-1.5,"entryPrice":100.75,"exitPrice":110.25,"entryReference":101,"exitReference":110},
        "hedge":{"quantity":2,"entryPrice":100.5,"exitPrice":109.5,"entryReference":100,"exitReference":110},
        "funding":3,"fees":1.25}"#;
    let v: serde_json::Value =
        serde_json::from_str(&pnl_json("attribute", worked).unwrap()).unwrap();
    assert_eq!(v["total"].as_f64(), Some(5.5));
    assert_eq!(v["priceHedge"].as_f64(), Some(5.0));
    let metrics = pnl_json(
        "metrics",
        r#"{"curve":[{"timestamp":0,"equity":100},{"timestamp":63072000000,"equity":200}],"periodsPerYear":1}"#,
    )
    .unwrap();
    let v: serde_json::Value = serde_json::from_str(&metrics).unwrap();
    assert!((v["cagr"].as_f64().unwrap() - (2f64.sqrt() - 1.0)).abs() < 1e-15);
    assert_eq!(v["maxDrawdown"].as_f64(), Some(0.0));
    assert!(v["sharpe"].is_null());
    assert_eq!(
        pnl_json("nope", "{}").unwrap_err().code(),
        ErrorCode::InvalidArgument
    );
}

mod properties {
    use super::*;
    use proptest::prelude::*;

    fn leg_strategy() -> impl Strategy<Value = Leg> {
        (
            -1e3..1e3f64,
            (1e-2..1e5f64, 1e-2..1e5f64),
            prop::option::of((0.98..1.02f64, 0.98..1.02f64)),
        )
            .prop_map(|(q, (f0, f1), refs)| Leg {
                quantity: q,
                entry_price: f0,
                exit_price: f1,
                entry_reference: refs.map(|r| f0 * r.0),
                exit_reference: refs.map(|r| f1 * r.1),
            })
    }

    proptest! {
        #![proptest_config(ProptestConfig::with_cases(5000))]
        #[test]
        fn parts_sum_to_total_and_total_is_cash(
            perp in leg_strategy(), hedge in leg_strategy(),
            funding in -1e4..1e4f64, fees in -10.0..1e3f64,
        ) {
            let p = HedgedPosition { perp, hedge, funding, fees };
            let a = attribute(&p).unwrap();
            let parts = a.funding + a.fees + a.basis + a.price_perp + a.price_hedge + a.slippage;
            prop_assert_eq!(parts.to_bits(), a.total.to_bits());
            let cash_terms = [
                funding,
                -fees,
                p.perp.quantity * p.perp.exit_price,
                -p.perp.quantity * p.perp.entry_price,
                p.hedge.quantity * p.hedge.exit_price,
                -p.hedge.quantity * p.hedge.entry_price,
            ];
            let cash: f64 = cash_terms.iter().sum();
            let scale: f64 = cash_terms.iter().map(|x| x.abs()).sum::<f64>()
                + 4.0 * (p.perp.quantity.abs() + p.hedge.quantity.abs()) * 1.1e5;
            prop_assert!((a.total - cash).abs() <= 1e-12 * scale, "{} vs {}", a.total, cash);
        }
    }
}

#[test]
fn zero_parts_are_positive_zero() {
    // Flat legs with falling prices: every product is −0 before canonicalization.
    let flat = |quantity: f64| Leg {
        quantity,
        entry_price: 110.0,
        exit_price: 100.0,
        entry_reference: None,
        exit_reference: None,
    };
    let p = HedgedPosition {
        perp: flat(0.0),
        hedge: flat(0.0),
        funding: -0.0,
        fees: 0.0,
    };
    let a = attribute(&p).unwrap();
    for part in [
        a.funding,
        a.fees,
        a.basis,
        a.price_perp,
        a.price_hedge,
        a.slippage,
        a.total,
    ] {
        assert_eq!(part.to_bits(), 0, "{a:?}");
    }
    // Opposite legs that match exactly: residual price is (q − q) × move = +0 × negative.
    let p = HedgedPosition {
        perp: flat(-2.0),
        hedge: Leg {
            quantity: 2.0,
            ..flat(0.0)
        },
        funding: 0.0,
        fees: -0.0,
    };
    let a = attribute(&p).unwrap();
    assert_eq!((a.price_perp.to_bits(), a.price_hedge.to_bits()), (0, 0));
    assert_eq!((a.fees.to_bits(), a.basis.to_bits()), (0, 0));
    // Long perp hedged by a short: basis is −1 × (1 × 0) = −0 before canonicalization.
    let p = HedgedPosition {
        perp: flat(1.0),
        hedge: flat(-1.0),
        funding: 0.0,
        fees: 0.0,
    };
    assert_eq!(attribute(&p).unwrap().basis.to_bits(), 0);
    // Two shorts filled at their references: slippage is −0 + −0.
    let p = HedgedPosition {
        perp: flat(-1.0),
        hedge: flat(-1.0),
        funding: 0.0,
        fees: 0.0,
    };
    assert_eq!(attribute(&p).unwrap().slippage.to_bits(), 0);
    let curve = equity_curve(-0.0, 0, &[]).unwrap();
    assert_eq!(curve[0].equity.to_bits(), 0);
}
