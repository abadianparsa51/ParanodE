#!/bin/sh
set -eu

target=${1:?Usage: sh os/make-persistence-image.sh OUTPUT [MIB]}
size=${2:-1024}
case "$size" in ''|*[!0-9]*) echo "Size must be an integer in MiB." >&2; exit 2;; esac
[ "$size" -ge 256 ] || { echo "Choose at least 256 MiB for the persistence image." >&2; exit 2; }
[ ! -e "$target" ] && [ ! -L "$target" ] || { echo "Output already exists: $target" >&2; exit 2; }
command -v mke2fs >/dev/null || { echo "Install e2fsprogs." >&2; exit 1; }

directory=$(dirname -- "$target")
workspace=$(mktemp -d "$directory/.pa-os-persistence.XXXXXX")
trap 'rm -f "$workspace/content/persistence.conf" "$workspace/data"; rmdir "$workspace/content" "$workspace"' EXIT
trap 'exit 1' HUP INT TERM
mkdir "$workspace/content"
printf '%s\n' '/home' '/etc/NetworkManager/system-connections source=network' '/var/lib/pa-os-system source=system-controls' > "$workspace/content/persistence.conf"
truncate -s "${size}M" "$workspace/data"
# Only a newly created regular file is passed to mke2fs.
mke2fs -q -t ext4 -m 0 -L pa-os-data -d "$workspace/content" "$workspace/data"
ln -- "$workspace/data" "$target"
printf 'Created persistence image: %s\n' "$target"
