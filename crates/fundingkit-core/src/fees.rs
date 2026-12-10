//! Trading costs: maker/taker fee mix, round-trip cost, and slippage from an
//! order book. All costs are decimal fractions of one leg's notional.

use crate::annualize::sum;
use crate::error::{Error, ErrorCode};
use crate::units::{checked, finite, invalid, Bps};

/// One market's fee schedule, per side traded, in basis points.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Fees {
    /// Fee for adding liquidity (negative = rebate).
    pub maker: Bps,
    /// Fee for taking liquidity.
    pub taker: Bps,
}

impl Fees {
    /// A fee schedule from maker and taker bps.
    pub fn new(maker: Bps, taker: Bps) -> Self {
        Fees { maker, taker }
    }

    /// Expected fee per fill when `maker_fraction` of volume fills as maker
    /// (0 = all taker, 1 = all maker).
    pub fn blended(self, maker_fraction: f64) -> Result<Bps, Error> {
        let f = fraction(maker_fraction)?;
        Bps::new(f * self.maker.value() + (1.0 - f) * self.taker.value())
    }
}

fn fraction(f: f64) -> Result<f64, Error> {
    if (0.0..=1.0).contains(&f) {
        Ok(f)
    } else {
        Err(invalid(format!("maker_fraction must be in 0..=1, got {f}")))
    }
}

/// Cost of opening and closing every leg once, as a decimal of one leg's
/// notional: `2 × Σ blended(legᵢ) / 10,000`.
///
/// Cash-and-carry passes `[perp, spot]`; a cross-venue perp/perp trade passes
/// `[perp_a, perp_b]`. Fails with `invalid_argument` if `legs` is empty or
/// `maker_fraction` is outside 0..=1.
pub fn round_trip_cost(legs: &[Fees], maker_fraction: f64) -> Result<f64, Error> {
    if legs.is_empty() {
        return Err(invalid("round_trip_cost needs at least one leg"));
    }
    let mut each = Vec::with_capacity(legs.len());
    for leg in legs {
        each.push(leg.blended(maker_fraction)?.to_decimal());
    }
    checked("the round-trip cost", 2.0 * sum(each))
}

/// Direction of a market order.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Side {
    /// Lifts asks, which must be sorted by ascending price.
    Buy,
    /// Hits bids, which must be sorted by descending price.
    Sell,
}

impl Side {
    /// Parse `"buy"` or `"sell"`.
    pub fn parse(s: &str) -> Result<Self, Error> {
        match s {
            "buy" => Ok(Side::Buy),
            "sell" => Ok(Side::Sell),
            _ => Err(invalid(format!(
                "unknown side {s:?}; expected \"buy\" or \"sell\""
            ))),
        }
    }
}

/// One price level of an order book.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct BookLevel {
    /// Price, > 0.
    pub price: f64,
    /// Size at that price in base units, > 0.
    pub size: f64,
}

/// Result of walking a book with a market order.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Fill {
    /// Volume-weighted average fill price.
    pub avg_price: f64,
    /// Price of the last level touched: a limit for an IOC that fills the
    /// same quantity.
    pub worst_price: f64,
    /// How much worse than the best price the average is, as a decimal
    /// (always ≥ 0): `(avg − best) / best` buying, `(best − avg) / best` selling.
    pub slippage: f64,
}

/// Fill `qty` against the side of the book `levels`, best price first.
///
/// Fails with `invalid_argument` if `qty` is not a positive finite number, the
/// book is empty, a level has a non-positive or non-finite price or size, or
/// prices are not strictly getting worse; and with `insufficient_liquidity`
/// if the book is shallower than `qty`.
pub fn walk_book(levels: &[BookLevel], side: Side, qty: f64) -> Result<Fill, Error> {
    if finite("qty", qty)? <= 0.0 {
        return Err(invalid(format!("qty must be > 0, got {qty}")));
    }
    let Some(best) = levels.first() else {
        return Err(invalid("the book is empty"));
    };
    let mut prev: Option<f64> = None;
    for (i, l) in levels.iter().enumerate() {
        if !(finite("price", l.price)? > 0.0 && finite("size", l.size)? > 0.0) {
            return Err(invalid(format!(
                "level {i} must have price > 0 and size > 0, got {l:?}"
            )));
        }
        if let Some(p) = prev {
            let worse = match side {
                Side::Buy => l.price > p,
                Side::Sell => l.price < p,
            };
            if !worse {
                return Err(invalid(format!(
                    "level {i} price {} must be strictly worse than {p} ({side:?})",
                    l.price
                )));
            }
        }
        prev = Some(l.price);
    }

    let mut remaining = qty;
    let mut notional = Vec::new();
    let mut worst = best.price;
    for l in levels {
        if remaining <= 0.0 {
            break;
        }
        let take = remaining.min(l.size);
        notional.push(take * l.price);
        remaining -= take;
        worst = l.price;
    }
    if remaining > 0.0 {
        return Err(Error::new(
            ErrorCode::InsufficientLiquidity,
            format!("the book holds {} less than qty {qty}", remaining),
        ));
    }
    let avg = checked("the average price", sum(notional) / qty)?;
    let slippage = match side {
        Side::Buy => (avg - best.price) / best.price,
        Side::Sell => (best.price - avg) / best.price,
    };
    Ok(Fill {
        avg_price: avg,
        worst_price: worst,
        slippage: slippage.max(0.0),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fees(m: f64, t: f64) -> Fees {
        Fees::new(Bps::new(m).unwrap(), Bps::new(t).unwrap())
    }
    fn lv(levels: &[(f64, f64)]) -> Vec<BookLevel> {
        levels
            .iter()
            .map(|&(price, size)| BookLevel { price, size })
            .collect()
    }

    #[test]
    fn blended() {
        let f = fees(1.0, 3.5);
        assert_eq!(f.blended(0.0).unwrap().value(), 3.5);
        assert_eq!(f.blended(1.0).unwrap().value(), 1.0);
        assert_eq!(f.blended(0.5).unwrap().value(), 2.25);
        assert_eq!(fees(-0.2, 2.0).blended(1.0).unwrap().value(), -0.2);
        for bad in [-0.1, 1.1, f64::NAN] {
            assert_eq!(
                f.blended(bad).unwrap_err().code(),
                ErrorCode::InvalidArgument
            );
        }
    }

    #[test]
    fn round_trip() {
        // HL perp taker 4.5bp + spot taker 7bp, all taker: 2 × 11.5bp = 0.0023.
        let c = round_trip_cost(&[fees(1.5, 4.5), fees(4.0, 7.0)], 0.0).unwrap();
        assert!((c - 0.0023).abs() < 1e-18);
        let c = round_trip_cost(&[fees(1.5, 4.5)], 1.0).unwrap();
        assert!((c - 0.0003).abs() < 1e-18);
        assert_eq!(
            round_trip_cost(&[], 0.0).unwrap_err().code(),
            ErrorCode::InvalidArgument
        );
        assert_eq!(
            round_trip_cost(&[fees(1.0, 1.0)], 2.0).unwrap_err().code(),
            ErrorCode::InvalidArgument
        );
    }

    #[test]
    fn walk_buy() {
        let asks = lv(&[(100.0, 1.0), (101.0, 2.0), (103.0, 5.0)]);
        let f = walk_book(&asks, Side::Buy, 2.0).unwrap();
        assert_eq!(f.avg_price, 100.5);
        assert_eq!(f.worst_price, 101.0);
        assert!((f.slippage - 0.005).abs() < 1e-15);
        let f = walk_book(&asks, Side::Buy, 0.5).unwrap();
        assert_eq!(
            (f.avg_price, f.worst_price, f.slippage),
            (100.0, 100.0, 0.0)
        );
        let f = walk_book(&asks, Side::Buy, 8.0).unwrap();
        assert_eq!(f.worst_price, 103.0);
        assert_eq!(f.avg_price, (100.0 + 202.0 + 515.0) / 8.0);
    }

    #[test]
    fn walk_sell() {
        let bids = lv(&[(100.0, 1.0), (99.0, 1.0)]);
        let f = walk_book(&bids, Side::Sell, 2.0).unwrap();
        assert_eq!(f.avg_price, 99.5);
        assert_eq!(f.worst_price, 99.0);
        assert!((f.slippage - 0.005).abs() < 1e-15);
    }

    #[test]
    fn walk_errors() {
        let asks = lv(&[(100.0, 1.0), (101.0, 2.0)]);
        let code = |l: &[BookLevel], s, q| walk_book(l, s, q).unwrap_err().code();
        assert_eq!(
            code(&asks, Side::Buy, 3.5),
            ErrorCode::InsufficientLiquidity
        );
        assert_eq!(code(&asks, Side::Sell, 1.0), ErrorCode::InvalidArgument);
        assert_eq!(code(&asks, Side::Buy, 0.0), ErrorCode::InvalidArgument);
        assert_eq!(code(&asks, Side::Buy, -1.0), ErrorCode::InvalidArgument);
        assert_eq!(code(&asks, Side::Buy, f64::NAN), ErrorCode::InvalidArgument);
        assert_eq!(code(&[], Side::Buy, 1.0), ErrorCode::InvalidArgument);
        assert_eq!(
            code(&lv(&[(100.0, 1.0), (100.0, 1.0)]), Side::Buy, 1.0),
            ErrorCode::InvalidArgument
        );
        for bad in [
            (0.0, 1.0),
            (1.0, 0.0),
            (-1.0, 1.0),
            (1.0, -1.0),
            (f64::NAN, 1.0),
        ] {
            assert_eq!(
                code(&lv(&[bad]), Side::Buy, 1.0),
                ErrorCode::InvalidArgument
            );
        }
        // equal prices are not "strictly worse" on either side
        assert_eq!(
            code(&lv(&[(100.0, 1.0), (100.0, 1.0)]), Side::Sell, 1.0),
            ErrorCode::InvalidArgument
        );
        // exactly the whole book is fine
        assert_eq!(walk_book(&asks, Side::Buy, 3.0).unwrap().worst_price, 101.0);
    }

    #[test]
    fn parse_side() {
        assert_eq!(Side::parse("buy").unwrap(), Side::Buy);
        assert_eq!(Side::parse("sell").unwrap(), Side::Sell);
        assert!(Side::parse("Buy").is_err());
    }
}
