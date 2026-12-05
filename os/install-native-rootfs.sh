#!/bin/sh
# Runs inside the existing PA.OS image builder, against its mounted rootfs.
set -eu
root=${1:?Pass the PA.OS rootfs}
source=${2:?Pass the ParanodE source mount}
wheels=${3:?Pass the native ARM64 wheelhouse}
output=${4:?Pass the evidence directory}
test -f "$root/etc/debian_version"
test -x "$root/opt/pa-os/venv/bin/python"
test -f "$source/native/qml/Main.qml"
test -d "$wheels"

release=$(readlink "$root/opt/pa-os/current")
case "$release" in /opt/pa-os/releases/*) ;; *) echo 'Invalid PA.OS release link' >&2; exit 1 ;; esac
chroot "$root" apt-get install -y --no-install-recommends \
    libegl1 libgl1 libxkbcommon0 libwayland-client0 libdbus-1-3 libfontconfig1 \
    libglib2.0-0t64 libopengl0 libatomic1 ngspice kicad kicad-footprints
chroot "$root" /usr/bin/kicad-cli version

# Preserve appliance-only modules and keep the pre-integration engine for recovery.
cp -a "$root$release/engine" "$root$release/engine.paos-original"
for component in engine native; do
    tar -C "$source" --exclude='__pycache__' -cf - "$component" | tar -C "$root$release" -xf -
done
ln -s current/native "$root/opt/pa-os/native"
brand=design/reference/ParanodE-UI-UX/assets/paranode-master.png
install -D -m 644 "$source/$brand" "$root/opt/pa-os/$brand"
install -d "$root/tmp/paranode-wheels"
cp "$wheels/"*.whl "$root/tmp/paranode-wheels/"
install -m 644 "$source/os/native-linux-arm64.lock" "$root/opt/pa-os/native-linux-arm64.lock"
chroot "$root" /opt/pa-os/venv/bin/python -m pip install --no-index --require-hashes --find-links /tmp/paranode-wheels -r /opt/pa-os/native-linux-arm64.lock
rm -r "$root/tmp/paranode-wheels"

cat > "$root/usr/local/bin/paranode-native" <<'EOF'
#!/bin/sh
set -eu
cd /opt/pa-os
set -a
. /etc/pa-os/pi.env
set +a
export QT_QPA_PLATFORM=wayland QT_QUICK_CONTROLS_STYLE=Basic
export PARANODE_KICAD=/usr/bin/kicad-cli
exec /opt/pa-os/venv/bin/python -B -m native.app --data /home/paos/.local/share/pa-os
EOF
chmod 755 "$root/usr/local/bin/paranode-native"
printf '\n/usr/local/bin/paranode-native &\n' >> "$root/etc/xdg/paos/labwc/autostart"
printf 'desktop\n' > "$root/etc/pa-os/session-mode"
touch "$root/etc/pa-os/paranode-native"
install -m 644 /source/os/raspberry-pi/provision.py "$root/usr/local/lib/pa-os/provision.py"

install -d "$root/tmp/paranode-qa/tests"
cp "$source/tests/test_native_ipc.py" "$source/tests/test_native_qt.py" \
    "$source/tests/test_native_studio_sdk.py" "$source/tests/test_spice.py" "$root/tmp/paranode-qa/tests/"
chroot "$root" chown -R paos:paos /tmp/paranode-qa
chroot "$root" runuser -u paos -- /bin/sh -c 'cd /tmp/paranode-qa && PARANODE_KICAD=/usr/bin/kicad-cli PARANODE_NGSPICE=/usr/bin/ngspice QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software QT_QUICK_CONTROLS_STYLE=Basic PYTHONPATH=/opt/pa-os /opt/pa-os/venv/bin/python -B -m unittest discover -s tests -v' > "$output/native-integration.log" 2>&1
cp "$root/tmp/paranode-qa/.work/native-qt/simulation-desktop.png" "$output/native-integration.png"
rm -r "$root/tmp/paranode-qa"
