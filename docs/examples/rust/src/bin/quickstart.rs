use fundingkit::{annualize, net_carry, normalize, to_interval, Interval, Method, Rate, RateUnit};

fn main() -> Result<(), fundingkit::Error> {
    let hour = Interval::parse("1h")?;
    // Binance quotes 0.01% per 8h settlement; Hyperliquid a decimal per hour.
    let binance = normalize(0.01, RateUnit::Percent, Interval::parse("8h")?)?;
    let hyperliquid = Rate::new(0.0000125, hour)?;

    let per_hour = to_interval(binance, hour)?;
    println!("{} per {}", per_hour.value(), per_hour.interval());
    println!("{:.6}", annualize(binance, Method::Simple)?);
    println!("{:.6}", annualize(hyperliquid, Method::Simple)?);

    let c = net_carry(hyperliquid, Interval::parse("72h")?, 0.0023, 10_000.0)?;
    println!("gross {} fees {} net {} apr {:.6}", c.gross, c.fees, c.net, c.apr);
    Ok(())
}
