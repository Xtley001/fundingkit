use fundingkit::{
    annualize, breakeven_hours, deannualize, round_trip_cost, to_interval, Bps, Fees, Interval, Method, Rate,
};

fn main() -> Result<(), fundingkit::Error> {
    let rate = Rate::new(0.0001, Interval::parse("8h")?)?;
    println!("{} ms", rate.interval().as_ms());
    println!("{}", to_interval(rate, Interval::parse("1h")?)?.value());
    println!("{}", annualize(rate, Method::Simple)?);
    println!("{}", annualize(rate, Method::Compound)?);
    println!("{}", deannualize(0.1095, Method::Simple, Interval::parse("8h")?)?.value());

    let perp = Fees::new(Bps::new(1.5)?, Bps::new(4.5)?);
    let spot = Fees::new(Bps::new(4.0)?, Bps::new(7.0)?);
    let cost = round_trip_cost(&[perp, spot], 0.0)?;
    println!("{cost}");
    let hourly = Rate::new(0.0001, Interval::parse("1h")?)?;
    println!("{:?}", breakeven_hours(hourly, cost)?);

    // Errors are values: a zero interval is refused.
    match Interval::parse("0h") {
        Ok(_) => unreachable!(),
        Err(e) => println!("error: {e}"),
    }
    Ok(())
}
