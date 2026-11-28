#!/bin/sh
set -eu

source_dir=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
build_dir=${1:-"$source_dir/os/build"}
command -v lb >/dev/null || { echo "Install Debian live-build on the Debian build host." >&2; exit 1; }

cd "$source_dir"
export SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$(date +%s)}
npm ci
npm run build
mkdir -p "$build_dir"
cd "$build_dir"

lb config --mode debian --distribution trixie --architectures amd64 \
    --binary-images iso-hybrid --bootloaders "grub-pc grub-efi" \
    --archive-areas "main non-free-firmware" --linux-flavours amd64 \
    --debian-installer none --iso-volume PA-OS --iso-application "PA OS" \
    --iso-publisher "PA OS contributors" --checksums sha256 \
    --bootappend-live "boot=live components persistence persistence-label=pa-os-data username=paos live-config.nocomponents=sudo live-config.noautologin quiet" \
    --bootappend-live-failsafe "boot=live components nopersistence username=paos live-config.nocomponents=sudo live-config.noautologin"

cp -R "$source_dir/os/config/." config/
payload=config/includes.chroot/opt/pa-os
mkdir -p "$payload/dist/pa-os/browser"
cp -R "$source_dir/engine/." "$payload/engine/"
find "$payload/engine" -type d -name __pycache__ -prune -exec rm -r -- {} +
cp -R "$source_dir/dist/pa-os/browser/." "$payload/dist/pa-os/browser/"
cp "$source_dir/requirements.txt" "$source_dir/LICENSE" "$payload/"
chmod +x config/hooks/live/*.hook.chroot config/includes.chroot/usr/local/bin/pa-os-*
if [ "$(id -u)" -eq 0 ]; then
    lb build
else
    sudo lb build
fi

