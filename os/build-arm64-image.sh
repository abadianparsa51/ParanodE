#!/bin/sh
# Entry point for the original PA.OS Raspberry Pi image builder.
set -eu

output=${1:?Usage: sh os/build-arm64-image.sh /output}
if [ "$(uname -s)" != Linux ] || [ "$(uname -m)" != aarch64 ]; then
    echo 'PA.OS image assembly requires an ARM64 Linux builder.' >&2
    exit 1
fi
if [ "$(id -u)" -ne 0 ]; then
    echo 'The PA.OS builder requires root for loop mounts and chroot.' >&2
    exit 1
fi
if [ -e "$output/paranode-os-arm64.img" ] || [ -e "$output/paranode-os-arm64.img.xz" ]; then
    echo 'Use an output directory without an existing release image.' >&2
    exit 1
fi

for input in /source/os/raspberry-pi/build-image.sh \
    /source/os/raspberry-pi/requirements-linux-arm64.lock \
    /payload/pa-os-pi3.tar.gz /payload/scratch-local/provenance.json; do
    if [ ! -s "$input" ]; then
        printf 'Missing PA.OS build input: %s\n' "$input" >&2
        exit 1
    fi
done
if [ ! -d /payload/wheels ] || [ ! -d /work ]; then
    echo 'Mount the PA.OS wheelhouse at /payload/wheels and build storage at /work.' >&2
    exit 1
fi

export PAOS_NATIVE_INTEGRATION=1
if [ -n "${PAOS_ARM64_BASE_IMAGE:-}" ]; then
    base=$PAOS_ARM64_BASE_IMAGE
    if [ ! -f "$base" ] || [ -L "$base" ]; then
        echo 'The PA.OS base must be a regular image file.' >&2
        exit 1
    fi
    expected=decdbcd8b1079898a1d8168f843e5db46f90d7719289fa000153082935e60e8b
    printf '%s  %s\n' "$expected" "$base" | sha256sum -c -
    mkdir -p "$output"
    cp --sparse=always "$base" "$output/paranode-os-arm64.img"
    exec sh /source/os/raspberry-pi/build-image.sh "$output" --resume
fi
exec sh /source/os/raspberry-pi/build-image.sh "$output"
