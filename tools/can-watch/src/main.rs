//! can-watch: print live CAN traffic from a SocketCAN interface, decoded with a
//! DBC file, using mt-can (the CAN crate behind CAN Explorer).
//!
//!   can-watch vcan0 ../../docs/can-demo.dbc [seconds]

use std::collections::BTreeMap;
use std::time::Duration;

use mt_can::{BusEvent, Dbc, InterfaceConfig, VirtualBus};

#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut args = std::env::args().skip(1);
    let ifname = args.next().unwrap_or_else(|| "vcan0".into());
    let dbc = match args.next() {
        Some(path) => Some(Dbc::parse(&std::fs::read_to_string(&path)?)?),
        None => None,
    };
    let seconds: u64 = args.next().map(|s| s.parse()).transpose()?.unwrap_or(10);

    let mut handle = mt_can::open(&InterfaceConfig::Socketcan { ifname: ifname.clone() }, &VirtualBus::new()).await?;
    let mut events = handle.take_events().ok_or("no event stream")?;
    println!("can-watch: {ifname} for {seconds}s{}", if dbc.is_some() { ", DBC decoding on" } else { "" });

    let mut counts: BTreeMap<u32, u64> = BTreeMap::new();
    let deadline = tokio::time::sleep(Duration::from_secs(seconds));
    tokio::pin!(deadline);
    loop {
        tokio::select! {
            _ = &mut deadline => break,
            _ = tokio::signal::ctrl_c() => break,
            ev = events.recv() => match ev {
                Some(BusEvent::Frame(tf)) => {
                    let f = &tf.frame;
                    *counts.entry(f.id).or_default() += 1;
                    let hex: Vec<String> = f.data.iter().map(|b| format!("{b:02X}")).collect();
                    let mut line = format!("{:>12.3}  {:>8}  [{}]  {:<23}", tf.ts_us as f64 / 1e6, format!("{:03X}", f.id), f.data.len(), hex.join(" "));
                    if let Some((msg, sigs)) = dbc.as_ref().and_then(|d| d.decode(f)) {
                        let s: Vec<String> = sigs.iter().map(|v| format!("{}={}", v.name, v.value)).collect();
                        line.push_str(&format!("  {} {}", msg.name, s.join(" ")));
                    }
                    println!("{line}");
                }
                Some(BusEvent::Error(e)) => println!("error: {e}"),
                Some(BusEvent::Info(i)) => println!("info: {i}"),
                Some(BusEvent::Closed(reason)) => { println!("closed: {reason:?}"); break; }
                None => break,
            },
        }
    }
    let summary: Vec<String> = counts.iter().map(|(id, n)| format!("{id:03X}={n}")).collect();
    println!("summary: {}", summary.join(" "));
    Ok(())
}
