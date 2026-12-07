# Watching the guest's CAN bus from the host

Goal: the Rust service in the QEMU guest talks CAN, and you watch (and
inject) that traffic on the host with ordinary SocketCAN tools, including
CAN Explorer.

## The path a frame takes

```
guest                                         host
─────                                         ────
can-demo@can0 ── CAN_RAW socket ─┐
                                  can0  (kvaser_pci driver, SJA1000)
                                   │
                         QEMU: -device kvaser_pci,canbus=canbus0
                         QEMU: -object can-bus,id=canbus0
                         QEMU: -object can-host-socketcan,if=vcan0,canbus=canbus0
                                   │
                                   └──────────────►  vcan0  ──►  CAN Explorer (SocketCAN driver)
                                                            ──►  can-watch (mt-can + DBC)
                                                            ◄──  host-can.py (sends 0x321)
```

Since part 3 the guest's controller is a **CTU CAN FD** card instead
(`-object can-bus,id=canbus1 -device ctucan_pci,canbus0=canbus0,canbus1=canbus1`,
driver `ctucanfd_pci`), running CAN FD at 500 kbit/s / 2 Mbit/s; the
Kvaser card is still available with `CAN_DEV=kvaser scripts/qemu-smoke.sh`.
The diagram and the logs below are from the first stage (Kvaser, classic
CAN). CAN FD across the bridge: [learning-guide.md, chapter 26](learning-guide.md#26-can-fd)
and [build-journal.md, part 3](build-journal.md#18-smoke-test-three-problems-all-in-the-test-or-the-emulator).

Frame ids used:

| Id | Sender | Payload |
|---|---|---|
| `0x100` | can-demo on guest `vcan0` (never leaves the guest) | `seq:u32 LE` + `"HBT1"` |
| `0x101` | can-demo on guest `can0`, so it reaches the host | `seq:u32 LE` + `"HBT1"` |
| `0x321` | `scripts/host-can.py` on the host | `"HOST"` + `count:u32 LE` |
| `0x200` | can-demo on guest `vcan0`, **CAN FD**, 64 bytes (part 3) | seq, `"FDT1"`, uptime, frames received, start count, pattern |
| `0x201` | can-demo on guest `can0`, **CAN FD**, 64 bytes, BRS (part 3) | same |
| `0x322` | `scripts/host-can.py`, **CAN FD**, 64 bytes, BRS (part 3) | `"HOSTFD01"`, `count:u32 LE`, pattern |

[`docs/can-demo.dbc`](can-demo.dbc) describes all three.

## Host prerequisites (need root, once per boot)

```sh
sudo modprobe vcan
sudo ip link add dev vcan0 type vcan
sudo ip link set up vcan0
```

The user ran these; nothing in this repo uses sudo. `vcan0` disappears on
reboot. To make it permanent, a systemd-networkd `.netdev` file on the host
(`/etc/systemd/network/80-vcan0.netdev` with `[NetDev] Name=vcan0 Kind=vcan`)
or a `modules-load.d` + unit would do; not done here because it changes the
host's system configuration.

## Why the kas container needs `--network host`

QEMU runs inside the kas Docker container. A container has its own network
namespace, and network interfaces (vcan0 included) belong to a namespace, so
by default QEMU's `can-host-socketcan` could not see the host's `vcan0`.
`scripts/qemu-smoke.sh` starts the container with

```sh
scripts/kas --runtime-args "--network host" shell kas/qemuarm64.yml -c "..."
```

which shares the host's network namespace. Opening a `CAN_RAW` socket needs
no extra privilege, so nothing else is required. (Running the Yocto-built
QEMU directly on the host would also work, but runqemu then needs paths from
inside the container; the container route was simpler.)

## In the guest

The PCI Kvaser card shows up and the drivers bind (from
[first-boot.log](first-boot.log)):

```
[   16.601056] sja1000 CAN netdevice driver
[   16.661625] kvaser_pci 0000:00:06.0: initializing device 10e8:8406
[   18.348260] kvaser_pci 0000:00:06.0 can0: setting BTR0=0x00 BTR1=0x1c
[  OK  ] Finished Configure bit rate and bring up CAN interface can0.
[  OK  ] Started CAN heartbeat sender and frame counter on can0.
```

`can-bitrate@can0.service` starts *because* `can0` appeared (it is wanted by
`sys-subsystem-net-devices-can0.device`); boot QEMU without the card and it
never runs, so no failed unit.

![Guest can0](images/guest-can0.png)

The journal lines of `can-demo[226]` (the can0 instance) count both its own
`0x101` heartbeats (looped back locally by SocketCAN) and the host's `0x321`
frames that crossed the bridge, with `heartbeat_missed=0`.

## On the host

### CAN Explorer

CAN Explorer is the user's own app (repo `voltrus-explorers`, app
`apps/can-explorer`, CAN crate `crates/mt-can`). It is a Tauri app built for
macOS first; this was its first Linux build here.

Built from a clean export of commit `1b37f62` (the working tree had
uncommitted changes from other work, so it was not built in place):

```sh
git -C …/voltrus-explorers archive HEAD | tar -x -C /run/media/dzul/yocto/host-tools/voltrus-explorers
cd /run/media/dzul/yocto/host-tools/voltrus-explorers && bun install
cd apps/can-explorer
CARGO_TARGET_DIR=/run/media/dzul/yocto/host-tools/target-canx bun run tauri build --no-bundle -- --locked
```

It builds and runs on Arch Linux (webkit2gtk-4.1) in about 16 minutes from
scratch. Connected with **Interface: SocketCAN, `vcan0`**, then **Open DBC →
docs/can-demo.dbc**, while `HOLD=600 scripts/qemu-smoke.sh` kept the guest
running:

![CAN Explorer, monitor view](images/can-explorer-monitor.png)

`101 EdgeHeartbeat` every 1.00 s with the `Seq` signal decoded (162 at that
moment), `321 HostPing` every ~500 ms.

![CAN Explorer, trace view](images/can-explorer-trace.png)

(A desktop notification in the top-right corner, unrelated to this project,
is masked in both screenshots; it also covers part of the trace toolbar.)

The GUI was driven with `xdotool` under Xwayland (`GDK_BACKEND=x11`) on an
empty workspace, and captured with `grim`. Monitor, SocketCAN and DBC
decoding are in CAN Explorer's free tier, so no licence key was needed.

### can-watch: the same, from a terminal, on mt-can

[`tools/can-watch`](../tools/can-watch) is a 54-line host tool that depends
on `mt-can` by path (`../../../voltrus-explorers/crates/mt-can`, so it needs
the sibling checkout) and uses its SocketCAN driver and DBC decoder.

![can-watch](images/host-can-watch.png)

The host has no `candump` (can-utils is not installed and installing it
needs root), so `can-watch` and `host-can.py` (Python's built-in `AF_CAN`
socket support) stand in for it on the host.

### Automated check

`qemu-smoke.sh` starts `host-can.py` on host `vcan0` before booting and reads
its summary afterwards: the final run received **518 guest heartbeats
(id 0x101)** over the ~9 minutes the bridge was up, and the guest's
`candump can0` saw the host's 0x321 frames, so both directions work.

## Evaluated alternatives (before the host had a vcan0)

Before the user created `vcan0`, the plan had to work without root. Notes
kept for reference:

- CAN Explorer supports four transports: **SLCAN** (serial), **gs_usb**,
  **SocketCAN** (Linux), and an in-process **virtual** bus. There is no
  network transport (no socketcand, cannelloni or SLCAN-over-TCP).
- SLCAN over a pseudo-terminal would work at the protocol level (QEMU
  virtio-serial → unix socket → `socat` → pty), but the app's port picker
  only lists ports that udev enumerates, so a pty cannot be selected in the
  GUI.
- Changes to CAN Explorer that would remove the need for root (not made,
  that repo was out of scope): a free-text serial port path, or a
  **socketcand** client transport in `mt-can` (`< open vcan0 >`, `< rawmode >`,
  frames as `< frame id sec.usec data >` over TCP), which would let it watch
  any remote SocketCAN bus, including a real device on the network.

## Reuse of mt-can inside the guest service: not done, and why

`mt-can` depends on tokio, tokio-serial and nusb (USB). For a small
embedded service that only needs one SocketCAN socket, that is a lot of
crates to vendor, cross-compile and audit in the Yocto recipe. can-demo
uses `libc` only. Sharing a crate would make sense if mt-can split its
frame/DBC code from its transports (feature flags), so the guest could use
the DBC decoder without the USB and serial stacks.
