#[path = "../../venue_probe.rs"]
mod venue_probe;
fn main() {
    let path = std::env::args().nth(1).expect("cases path");
    println!(
        "{}",
        venue_probe::batch(&std::fs::read_to_string(path).unwrap())
    );
}
