#!/bin/sh
set -eu

source_dir=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
cd "${1:-"$source_dir/os/build"}"
iso=live-image-amd64.hybrid.iso
test -s "$iso"
mkdir -p release
ln -- "$iso" "release/$iso"
xorriso -indev "$iso" -report_el_torito plain > "release/$iso.boot-catalog.txt"
grep -q "El Torito boot img.* BIOS " "release/$iso.boot-catalog.txt"
grep -q "El Torito boot img.* UEFI " "release/$iso.boot-catalog.txt"
xorriso -indev "$iso" -report_system_area plain > "release/$iso.system-area.txt"
sha256sum "$iso" > "release/$iso.sha256"
install -m 0644 live-image-amd64.packages release/debian-packages.txt
for file in chroot/opt/pa-os/release/*; do
    install -m 0644 "$file" release/
done
install -m 0644 "$source_dir/docs/iso-verification.md" release/iso-verification.md
