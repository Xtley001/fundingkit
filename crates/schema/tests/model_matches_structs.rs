//! The codegen model must describe exactly what serde produces, field by field.

use fundingkit_schema::model::{camel, Ty, TypeDef};
use fundingkit_schema::*;
use serde_json::{json, Value};
use std::collections::BTreeSet;

fn leg() -> Leg {
    Leg {
        venue: "hyperliquid".into(),
        symbol: "BTC".into(),
        kind: LegKind::Perp,
        side: Side::Short,
        qty: 0.5,
        entry_price: 100_000.0,
    }
}

/// (full instance, minimal instance) for every struct; all enum variants.
fn samples(name: &str) -> (Value, Value) {
    let pair = |full: Value, min: Value| (full, min);
    match name {
        "FundingRate" => {
            let min = FundingRate {
                venue: "hyperliquid".into(),
                symbol: "BTC".into(),
                base: "BTC".into(),
                quote: "USD".into(),
                rate: 0.0000125,
                interval_ms: 3_600_000,
                timestamp: 1_765_000_000_000,
                next_funding_time: None,
                predicted: None,
                premium: None,
                interest_rate: None,
                cap: None,
                floor: None,
                mark_price: None,
                index_price: None,
                open_interest_usd: None,
            };
            let full = FundingRate {
                next_funding_time: Some(1_765_003_600_000),
                predicted: Some(true),
                premium: Some(0.0000025),
                interest_rate: Some(0.00001),
                cap: Some(0.04),
                floor: Some(-0.04),
                mark_price: Some(100_000.5),
                index_price: Some(100_000.0),
                open_interest_usd: Some(2.5e9),
                ..min.clone()
            };
            pair(
                serde_json::to_value(full).unwrap(),
                serde_json::to_value(min).unwrap(),
            )
        }
        "FundingPayment" => {
            let p = FundingPayment {
                venue: "binance".into(),
                symbol: "BTCUSDT".into(),
                timestamp: 1,
                amount: 1.25,
                rate: 0.0001,
                position_size: -0.5,
            };
            let v = serde_json::to_value(p).unwrap();
            pair(v.clone(), v)
        }
        "Fees" => {
            let min = Fees {
                maker_perp: 0.00015,
                taker_perp: 0.00045,
                maker_spot: None,
                taker_spot: None,
                source: FeeSource::Tier,
            };
            let full = Fees {
                maker_spot: Some(0.0004),
                taker_spot: Some(0.0007),
                ..min.clone()
            };
            pair(
                serde_json::to_value(full).unwrap(),
                serde_json::to_value(min).unwrap(),
            )
        }
        "Leg" => {
            let v = serde_json::to_value(leg()).unwrap();
            pair(v.clone(), v)
        }
        "CarryPosition" => {
            let v = serde_json::to_value(CarryPosition {
                legs: vec![leg()],
                opened_at: 5,
            })
            .unwrap();
            pair(v.clone(), v)
        }
        "FeeSource" => {
            let all = [FeeSource::Live, FeeSource::Tier, FeeSource::Fallback];
            pair(serde_json::to_value(all).unwrap(), Value::Null)
        }
        "LegKind" => pair(
            serde_json::to_value([LegKind::Perp, LegKind::Spot, LegKind::Future]).unwrap(),
            Value::Null,
        ),
        "Side" => pair(
            serde_json::to_value([Side::Long, Side::Short]).unwrap(),
            Value::Null,
        ),
        "CarrySource" => pair(
            serde_json::to_value([
                CarrySource::Funding,
                CarrySource::Basis,
                CarrySource::Lending,
                CarrySource::Borrow,
                CarrySource::Staking,
            ])
            .unwrap(),
            Value::Null,
        ),
        "Compounding" => pair(
            serde_json::to_value([
                Compounding::Simple,
                Compounding::Compound,
                Compounding::Continuous,
            ])
            .unwrap(),
            Value::Null,
        ),
        "FuturesQuote" => {
            let v = serde_json::to_value(FuturesQuote {
                venue: "binance".into(),
                symbol: "BTCUSDT_261225".into(),
                base: "BTC".into(),
                quote: "USDT".into(),
                expiry: 1_798_185_600_000,
                price: 47_890.5,
                index_price: 47_870.25,
                timestamp: 1_797_171_813_000,
                inverse: false,
            })
            .unwrap();
            pair(v.clone(), v)
        }
        "RateQuote" => {
            let v = serde_json::to_value(RateQuote {
                source: CarrySource::Lending,
                venue: "aave".into(),
                asset: "USDC".into(),
                rate: 0.05,
                compounding: Compounding::Compound,
                tenor_ms: 86_400_000,
                timestamp: 1,
            })
            .unwrap();
            pair(v.clone(), v)
        }
        "CarryPoint" => {
            let min = CarryPoint {
                source: CarrySource::Funding,
                venue: "binance".into(),
                symbol: "BTCUSDT".into(),
                tenor_ms: 28_800_000,
                rate: 0.1095,
                compounding: Compounding::Simple,
                timestamp: 1,
                expiry: None,
            };
            let full = CarryPoint {
                source: CarrySource::Basis,
                expiry: Some(2),
                ..min.clone()
            };
            pair(
                serde_json::to_value(full).unwrap(),
                serde_json::to_value(min).unwrap(),
            )
        }
        other => panic!("no sample for model type {other}: add one to this test"),
    }
}

fn json_kind_ok(ty: Ty, v: &Value) -> bool {
    match ty {
        Ty::Str | Ty::Named(_) => v.is_string() || v.is_object(),
        Ty::Float => v.is_number(),
        Ty::Int => v.is_i64() || v.is_u64(),
        Ty::Bool => v.is_boolean(),
        Ty::ListOf(_) => v.is_array(),
    }
}

#[test]
fn model_matches_serde_output() {
    for def in MODEL {
        let (full, min) = samples(def.name());
        match def {
            TypeDef::Enum { variants, .. } => {
                let got: Vec<&str> = full
                    .as_array()
                    .unwrap()
                    .iter()
                    .map(|v| v.as_str().unwrap())
                    .collect();
                assert_eq!(&got, variants, "{}", def.name());
            }
            TypeDef::Struct { name, fields, .. } => {
                let keys = |v: &Value| {
                    v.as_object()
                        .unwrap()
                        .keys()
                        .cloned()
                        .collect::<BTreeSet<_>>()
                };
                let all: BTreeSet<String> = fields.iter().map(|f| camel(f.name)).collect();
                let required: BTreeSet<String> = fields
                    .iter()
                    .filter(|f| !f.optional)
                    .map(|f| camel(f.name))
                    .collect();
                assert_eq!(keys(&full), all, "{name}: full instance fields");
                assert_eq!(keys(&min), required, "{name}: minimal instance fields");
                for f in *fields {
                    let v = &full[camel(f.name)];
                    assert!(
                        json_kind_ok(f.ty, v),
                        "{name}.{}: {v} does not match {:?}",
                        f.name,
                        f.ty
                    );
                }
            }
        }
    }
}

#[test]
fn rejects_unknown_fields_and_bad_enums() {
    let mut v = serde_json::to_value(leg()).unwrap();
    v["extra"] = json!(1);
    assert!(serde_json::from_value::<Leg>(v).is_err());
    let mut v = serde_json::to_value(leg()).unwrap();
    v["side"] = json!("Short");
    assert!(serde_json::from_value::<Leg>(v).is_err());
}

#[test]
fn golden_schema_fixtures_round_trip() {
    let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../fixtures/schema");
    let mut n = 0;
    for entry in std::fs::read_dir(&dir).unwrap() {
        let path = entry.unwrap().path();
        let doc: Value = serde_json::from_str(&std::fs::read_to_string(&path).unwrap()).unwrap();
        let ty = doc["type"].as_str().unwrap();
        for item in doc["valid"].as_array().unwrap() {
            let back = match ty {
                "FundingRate" => serde_json::to_value(
                    serde_json::from_value::<FundingRate>(item.clone()).unwrap(),
                ),
                "FundingPayment" => serde_json::to_value(
                    serde_json::from_value::<FundingPayment>(item.clone()).unwrap(),
                ),
                "Fees" => {
                    serde_json::to_value(serde_json::from_value::<Fees>(item.clone()).unwrap())
                }
                "CarryPosition" => serde_json::to_value(
                    serde_json::from_value::<CarryPosition>(item.clone()).unwrap(),
                ),
                "FuturesQuote" => serde_json::to_value(
                    serde_json::from_value::<FuturesQuote>(item.clone()).unwrap(),
                ),
                "RateQuote" => {
                    serde_json::to_value(serde_json::from_value::<RateQuote>(item.clone()).unwrap())
                }
                "CarryPoint" => serde_json::to_value(
                    serde_json::from_value::<CarryPoint>(item.clone()).unwrap(),
                ),
                other => panic!("unknown type {other} in {}", path.display()),
            }
            .unwrap();
            assert_eq!(&back, item, "{}", path.display());
            n += 1;
        }
        for item in doc["invalid"].as_array().unwrap() {
            let ok = match ty {
                "FundingRate" => serde_json::from_value::<FundingRate>(item.clone()).is_ok(),
                "FundingPayment" => serde_json::from_value::<FundingPayment>(item.clone()).is_ok(),
                "Fees" => serde_json::from_value::<Fees>(item.clone()).is_ok(),
                "CarryPosition" => serde_json::from_value::<CarryPosition>(item.clone()).is_ok(),
                "FuturesQuote" => serde_json::from_value::<FuturesQuote>(item.clone()).is_ok(),
                "RateQuote" => serde_json::from_value::<RateQuote>(item.clone()).is_ok(),
                "CarryPoint" => serde_json::from_value::<CarryPoint>(item.clone()).is_ok(),
                _ => unreachable!(),
            };
            assert!(!ok, "{} accepted invalid {item}", path.display());
        }
    }
    assert!(n >= 4, "expected schema fixtures in {}", dir.display());
}
