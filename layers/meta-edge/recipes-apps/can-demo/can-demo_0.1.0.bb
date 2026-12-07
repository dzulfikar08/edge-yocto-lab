SUMMARY = "SocketCAN heartbeat and CAN FD telemetry sender, frame counter (Rust, systemd service)"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://LICENSE;md5=2fefc700d86bddda65f26abdf6f0a843"

# The source is apps/can-demo in this repository, fetched with git at a fixed
# commit (SRCREV) rather than copied from the working tree (file://). So the
# image records exactly which app commit it contains (package version
# 0.1.0+git<rev>, the SPDX SBOM, buildhistory), uncommitted edits never leak
# into a build, and the same SRCREV gives the same source on any machine.
#
# EDGE_REPO_DIR (layer.conf) is this repository's top directory; in the kas
# container that is /repo. protocol=file: a local clone, no network.
#
# Bumping the app: commit the change under apps/can-demo, then set SRCREV to
# that commit (git rev-parse HEAD) in a second commit; if Cargo.lock changed,
# run `bitbake -c update_crates can-demo` and commit can-demo-crates.inc too.
SRC_URI = " \
    git://${EDGE_REPO_DIR};protocol=file;branch=main;subpath=apps/can-demo \
    file://can-demo@.service \
    file://can-demo-can0.default \
"
# "can-demo: CAN FD telemetry next to the classic heartbeat"
SRCREV = "4ba7504bea247647ed1ac48961706860513a1014"
# "+git" makes bitbake append the commit: 0.1.0+git0+4ba7504bea
PV = "0.1.0+git"
# subpath= unpacks apps/can-demo into ${UNPACKDIR}/can-demo.
S = "${UNPACKDIR}/can-demo"

# cargo: builds with the Yocto Rust toolchain, offline, from vendored crates.
# ptest-cargo (inherits cargo): with "ptest" in DISTRO_FEATURES, also builds
# the crate's `cargo test` binaries for the target and packages them with a
# run-ptest script in can-demo-ptest (run on the device by ptest-runner).
# cargo-update-recipe-crates: `bitbake -c update_crates can-demo` rewrites
# can-demo-crates.inc from Cargo.lock.
inherit ptest-cargo cargo-update-recipe-crates systemd
require ${BPN}-crates.inc

SYSTEMD_SERVICE:${PN} = "can-demo@can0.service can-demo@vcan0.service"
# The template behind the instances is not added automatically (see can-setup).
FILES:${PN} += "${systemd_system_unitdir}/can-demo@.service"

do_install:append() {
    install -d ${D}${systemd_system_unitdir}
    install -m 0644 ${UNPACKDIR}/can-demo@.service ${D}${systemd_system_unitdir}/
    install -d ${D}${sysconfdir}/default
    install -m 0644 ${UNPACKDIR}/can-demo-can0.default ${D}${sysconfdir}/default/can-demo-can0
}
