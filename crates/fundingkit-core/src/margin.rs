//! Hyperliquid linear USD perps. Other positions remain at their current marks.
use crate::units::{checked, finite, invalid};
use crate::Error;

macro_rules! unit {
    ($name:ident) => {
        #[derive(Clone, Copy, Debug, PartialEq, PartialOrd)]
        pub struct $name(f64);
        impl $name {
            pub fn new(value: f64) -> Result<Self, Error> {
                finite(stringify!($name), value).map(Self)
            }
            pub fn value(self) -> f64 {
                self.0
            }
        }
    };
}
unit!(Usd);
unit!(Price);
unit!(SignedQty);
unit!(Fraction);

/// Tiers in ascending lower-bound order, starting at zero.
pub struct MarginTable(Vec<(Usd, u32)>);

impl MarginTable {
    pub fn from_columns(bounds: &[f64], leverage: &[f64]) -> Result<Self, Error> {
        if bounds.len() != leverage.len() {
            return Err(invalid("margin tier column length mismatch"));
        }
        let tiers = bounds
            .iter()
            .zip(leverage)
            .map(|(&floor, &max)| {
                if max.fract() != 0.0 || !(1.0..=f64::from(u32::MAX)).contains(&max) {
                    return Err(invalid("max leverage must be a positive integer"));
                }
                Ok((Usd::new(floor)?, max as u32))
            })
            .collect::<Result<_, _>>()?;
        Self::new(tiers)
    }
    pub fn new(tiers: Vec<(Usd, u32)>) -> Result<Self, Error> {
        if tiers.first().map(|t| t.0 .0) != Some(0.0)
            || tiers.iter().any(|t| t.1 == 0)
            || tiers
                .windows(2)
                .any(|w| w[0].0 >= w[1].0 || w[0].1 < w[1].1)
        {
            return Err(invalid("invalid Hyperliquid margin tiers"));
        }
        Ok(Self(tiers))
    }
    pub fn maintenance(&self, notional: Usd) -> Result<Usd, Error> {
        if notional.0 < 0.0 {
            return Err(invalid("negative notional"));
        }
        let mut total = 0.0;
        for (i, &(floor, leverage)) in self.0.iter().enumerate() {
            if notional <= floor {
                break;
            }
            let end = self
                .0
                .get(i + 1)
                .map_or(notional.0, |t| t.0 .0.min(notional.0));
            total += (end - floor.0) / (2.0 * f64::from(leverage));
        }
        Usd::new(total)
    }

    /// Equity net of maintenance on all other cross positions, or isolated equity.
    pub fn liquidation_price(
        &self,
        mark: Price,
        qty: SignedQty,
        equity: Usd,
    ) -> Result<Option<Price>, Error> {
        if mark.0 <= 0.0 || qty.0 == 0.0 {
            return Err(invalid("require positive mark and nonzero position"));
        }
        let size = qty.0.abs();
        let notional = Usd::new(mark.0 * size)?;
        if equity <= self.maintenance(notional)? {
            return Ok(Some(mark));
        }
        let mut deduction = 0.0;
        let mut last_rate = 0.0;
        for (i, &(floor, leverage)) in self.0.iter().enumerate() {
            let rate = 0.5 / f64::from(leverage);
            deduction += floor.0 * (rate - last_rate);
            last_rate = rate;
            // Solve equity + q*(P-mark) = |q|*P*rate - deduction.
            let price = checked(
                "liquidation price",
                (mark.0 * qty.0 - equity.0 - deduction) / (qty.0 - size * rate),
            )?;
            if price <= 0.0 && i == 0 {
                return Ok(None);
            }
            if self.0.get(i + 1).map_or(true, |t| price * size <= t.0 .0) {
                return Ok(Some(Price(price)));
            }
        }
        unreachable!("the final tier is unbounded")
    }

    /// Minimum perp equity for a matched short perp/long spot at a stressed mark.
    /// Spot inventory is unavailable to meet perp maintenance.
    pub fn required_perp_equity(
        &self,
        mark: Price,
        qty: SignedQty,
        shock: Fraction,
        buffer: Usd,
    ) -> Result<Usd, Error> {
        if mark.0 <= 0.0 || qty.0 >= 0.0 || shock.0 < 0.0 || buffer.0 < 0.0 {
            return Err(invalid(
                "expected short, positive mark, nonnegative upside shock and buffer",
            ));
        }
        let notional = -qty.0 * mark.0;
        let loss = notional * shock.0;
        let maintenance = self.maintenance(Usd::new(notional + loss)?)?;
        Usd::new(loss + maintenance.0 + buffer.0)
    }
}

/// Fractional adverse mark move. Already liquidatable positions have zero distance.
pub fn liquidation_distance(
    mark: Price,
    liquidation: Option<Price>,
) -> Result<Option<Fraction>, Error> {
    if mark.0 <= 0.0 || liquidation.is_some_and(|p| p.0 < 0.0) {
        return Err(invalid("invalid mark or liquidation price"));
    }
    liquidation
        .map(|p| Fraction::new((p.0 - mark.0).abs() / mark.0))
        .transpose()
}

/// Signed USDC: positive moves spot cash to perp. Reject an infeasible transfer.
pub fn transfer(
    required: Usd,
    equity: Usd,
    spot_cash: Usd,
    withdrawable: Usd,
) -> Result<Usd, Error> {
    if required.0 < 0.0 || spot_cash.0 < 0.0 || withdrawable.0 < 0.0 {
        return Err(invalid("negative collateral limit"));
    }
    let delta = Usd::new(required.0 - equity.0)?;
    if delta.0 > spot_cash.0 || -delta.0 > withdrawable.0 {
        return Err(invalid("insufficient transferable USDC"));
    }
    Ok(delta)
}
