# Restoring the Yocto / Zephyr workspace

On 2026-11-25 the build workspace on the external SSD (`Data/yocto-work.ext4`, mounted at
`/run/media/dzul/yocto`) was trimmed to save space. What was removed can all be rebuilt; what makes a
rebuild fast was kept.

## What is still in the image

- `work/`: the upstream layers (bitbake, openembedded-core, meta-yocto, meta-openembedded,
  meta-rauc) at the commits in `layers.txt`.
- `downloads/` (source tarballs and git mirrors) and `sstate/` (shared state cache): a rebuild
  reuses these instead of downloading and compiling everything again.
- `build/conf/` (also copied to `conf/` here).
- `zephyr/`: the west workspace (`ws/`, Zephyr + cmsis + hal_stm32), Zephyr SDK 0.16.8, Renode,
  the Python venv, `dl/`, and the last edge image.
- `qemu-upstream/`: QEMU with the ctucan fault-confinement patch (also in `qemu-ctucan/` here, with
  its base commit; v1 was sent to qemu-devel, see `docs/upstream`).

## What was removed

- `build/tmp/` (32 GB of build output), `public-check/` (a second clean build used to check the
  public instructions), `explorers-target/` and `host-tools/` (cargo build output and an export of
  voltrus-explorers), `zephyr/build/` and `zephyr/cargo-target/`.
- Logs and the CVE reports (before, after, after-bump) were archived first to
  `Data/yocto-logs-and-cve-reports-2026-11.tgz`.

## Getting it back

1. Plug in the SSD and mount the image: `udisksctl loop-setup -f /run/media/dzul/Data/yocto-work.ext4`
   (it mounts at `/run/media/dzul/<label>`, or `udisksctl mount -b /dev/loopN`).
2. The image was shrunk to fit its contents. Grow it before a full build (the build needs about
   35 GB free), with the image unmounted:
   ```sh
   udisksctl unmount -b /dev/loopN && udisksctl loop-delete -b /dev/loopN
   truncate -s 90G /run/media/dzul/Data/yocto-work.ext4
   e2fsck -f /run/media/dzul/Data/yocto-work.ext4 && resize2fs /run/media/dzul/Data/yocto-work.ext4
   ```
3. The build looks for this repo at `<image>/repo` (see `conf/bblayers.conf`):
   `ln -s <path to this checkout> <image>/repo` (the repo was called
   `voltrus-yocto` until 2026-12-07; if `<image>/repo` still points at the old
   folder name, re-point it with `ln -sfn`).
4. `cd <image> && source work/openembedded-core/oe-init-build-env build && bitbake edge-image`.
   With `downloads/` and `sstate/` in place this mostly unpacks cached results.

If the image itself is lost: clone the layers at the commits in `layers.txt` into `work/`, copy
`conf/` to `build/conf/`, and run step 4 (a full build from scratch takes hours and downloads about
10 GB). For Zephyr: `west init -l` with `zephyr/west-config`, then `west update`, and install SDK
0.16.8.
