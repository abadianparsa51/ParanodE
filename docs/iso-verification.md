# Debian Live release verification

## Build and verify on amd64 Linux

Use Debian trixie with Node.js 22, npm, live-build, xorriso, debootstrap and squashfs-tools. QEMU, OVMF and e2fsprogs are needed to verify the image. The build stage needs network access to acquire Debian, Python and PlatformIO packages. The resulting image bundles the firmware dependencies for offline use.

```sh
mkdir -p os/build/release
sh os/build-image.sh
sudo sh os/collect-release.sh
python3 os/verify-live.py os/build/release/live-image-amd64.hybrid.iso os/build/release/verification
python3 os/release-manifest.py os/build/release
```

The manually dispatched **Debian Live image** workflow runs these stages and publishes the image, SHA-256 checksum, El Torito catalog, Debian and Python package manifests, toolchain inventory, build log and VM evidence. The ISO catalog records its boot entries. The VM step separately boots both firmware modes with the guest network adapter disabled, reaches the kiosk, compiles Proximity LED and checks a saved project after reboot using a disposable persistent disk. Inspect `verification/result.json` for completed checks. [Debian Live workflow](../.github/workflows/debian-live.yml)

## Prepare a persistent live session

The main boot entry looks for an ext4 volume labeled `pa-os-data`. The image stores persistent project data under `/home/paos/.local/share/pa-os` and the compiler cache links under `/home/paos/.cache/pa-os`. Provide a volume with the following `persistence.conf` at its root.

```text
/home
/etc/NetworkManager/system-connections source=network
```

The **Temporary session** and **Recovery** entries start without Live persistence. Use the normal boot entry to test project recovery from the persistent volume. To create a fresh disposable QEMU persistence disk use `sh os/make-persistence-image.sh paos-data.ext4 1024`. The helper accepts an unused regular-file path. Installation to SSD and physical USB provisioning are separate operations. [Debian Live manual](https://live-team.pages.debian.net/live-manual/html/live-manual.en.html) · [Workspace storage and recovery](storage.md)

## Verify a release signature

An operator with a release signing key can authenticate the artifact manifest. Enroll the public key from a trusted source separately from the downloaded release. Use a dedicated OS release key directory distinct from scenario-package keys.

```sh
python -m engine.os_release sign os/build/release/release-manifest.json --key /path/to/release-private.pem --output os/build/release/release-manifest.sig
python -m engine.os_release trust-key /path/to/release-public.pem --keys /path/to/trusted-os-keys
python -m engine.os_release verify os/build/release/release-manifest.sig --keys /path/to/trusted-os-keys
```

The verifier checks the Ed25519 signature and streams every listed file to validate its size and SHA-256. Signing and verification apply to the distribution artifacts. Installing system updates and recovering an interrupted update require an update mechanism.

## Physical acceptance

1. Record the image SHA-256 and boot the USB on the target PC. Measure time to the usable workspace, idle RAM and CPU, and storage usage.
2. With networking disabled, save a named Proximity LED project, confirm the wiring, connect the board, build and flash it from PA OS, and record the firmware hash, reported revisions and serial logs.
3. Observe the distance reading and LED, change the threshold with Apply, verify the acknowledgment, and roll back. Power-cycle the board and verify independent execution.
4. Shut down and boot the same Live USB again. Confirm the project, layout, package lock, approvals and device history survived. Record each check with the machine, board and boot mode.

[Bench commissioning](commissioning.md) · [Implementation status](../IMPLEMENTATION_STATUS.md)
