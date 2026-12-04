# PA OS

PA OS is a local workspace for designing ESP32 projects. Choose a board, add hardware modules, review the wiring, and assemble sensor-to-actuator rules. The generated firmware evaluates rules on the board after deployment.

Start with the **Proximity LED** template. Its first vertical slice uses an ESP32 DevKit V1, HC-SR04 and a current-limited LED. [Bench commissioning](docs/commissioning.md)

## Development launcher on macOS and Linux

Use Python 3.12 and Node.js 22. Run `./paranode setup` to install the project dependencies and build the web migration UI. Setup uses a local `.venv312`, the existing dependency manifests, and pinned development constraints. Run `./paranode doctor` to check the environment and local engineering tools.

- `./paranode native` launches the Qt/QML desktop.
- `./paranode web` serves the Angular migration UI on port 8765.
- `./paranode test` runs the host test suite. Pass unittest discovery arguments to select a focused suite.
- `./paranode develop` runs the existing development supervisor.
- `./paranode status`, `./paranode stop`, `./paranode logs` and `./paranode checkpoint` expose the workspace runtime and recovery records.

Both UIs use the workspace data in `.work`. Set `PAOS_DATA` to use a separate workspace.

## Run on Windows

Use Node.js 22 and Python 3.10 or later. From PowerShell in this folder, run:

```powershell
.\Start-PAOS.ps1
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). The first launch installs the host dependencies. The first compile for each ESP32 architecture downloads the pinned PlatformIO toolchain. Subsequent builds can use the local PlatformIO cache. Projects and compiled application binaries are stored in `.work`. Set `PAOS_DATA` to give the workspace a different data directory.

If ESP32-S3 GCC reports `CreateProcess: No such file or directory` with multiple long, versioned packages installed, select a short local `PLATFORMIO_CORE_DIR` before starting PA OS. The shorter path reduces repeated SDK include paths in the Windows compiler command. An empty cache downloads the toolchain on its first build.

## Run on Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci
npm run build
.venv/bin/python -m engine.server
```

USB serial access requires permission to open the device, typically membership in `dialout` on Debian.

## Project workflow

1. Choose the exact board profile in **Board Manager**. Connect the programmer or USB cable and select the port.
2. Install the desired module profiles from **Module Store**. The supported modules ship with the workspace.
3. Review GPIO assignments in **Wiring Studio**. Use the physical board labels to check each connection. Confirm required level shifting, external power, and any selected boot-pin exception.
4. Add sensor conditions and actuator actions in **Scenario Studio**. Set a release delay to keep an action active after the last matching sample. If several rules target one actuator, the first active rule supplies its action value.
5. Open **Simulation Studio** to test input values and missing readings on a virtual clock.
6. Use **Compile firmware** for a build without connected hardware. Use **Apply changes** to update parameters and rules over USB when a runtime with the same board, pins, and drivers answers. The board acknowledges the update after writing it to NVS. Use **Flash firmware** explicitly to install or replace an incompatible runtime. A device with a recorded compatible revision can reapply it from Deploy Center after the wiring checks.
7. Open **Live Monitor** for runtime revisions, readings, serial output, and the latest OV2640 JPEG while a camera rule is active and USB is connected.

The resulting `firmware.bin` is the ESP32 application image. Deploy Center uses PlatformIO and esptool to upload the required images at the correct addresses. For portable builds, export the generated PlatformIO source project.

### Board and module profiles

The board profiles target the 30-pin ESP32 DevKit V1, AI Thinker ESP32-CAM, and a 4 MB native-USB ESP32-S3 Super Mini. Super Mini pinouts and flash configurations vary by vendor. Select the profile only after comparing it with your board. When using ESP32-CAM, leave the microSD slot empty. A manual USB-to-UART adapter may require putting GPIO 0 low for bootloader entry, then releasing it and resetting after upload. [Espressif bootloader documentation](https://docs.espressif.com/projects/esptool/en/latest/esp32/advanced-topics/boot-mode-selection.html)

The bundled catalog includes HC-SR04, HC-SR505, SW18010P, TCRT5000, SG90, JQC-3FF, ADXL345, OV2640, and a current-limited LED. The SW18010P and TCRT5000 profiles expect 3.3 V-compatible digital comparator breakouts. The JQC-3FF profile expects an externally powered active-high relay module with an appropriate driver circuit. GPIO validation uses the selected board profile and stated wiring, and the current budget is an estimate.

**Smart Radar** combines the HC-SR04, SG90, and OV2640 on ESP32-CAM. It uses GPIO 15 as an explicit, guarded assignment for servo PWM. **Energy Saver** uses PIR motion to drive a relay. **Security Monitor** captures camera frames on motion. **Distance Controller** drives a relay from distance.

## Build the Debian Live kiosk

Use a Debian trixie amd64 build host with `live-build`, Node.js 22, npm, network access, and sudo. From this folder, build and collect the release.

```sh
mkdir -p os/build/release
sh os/build-image.sh
sudo sh os/collect-release.sh
python3 os/verify-live.py os/build/release/live-image-amd64.hybrid.iso os/build/release/verification
python3 os/release-manifest.py os/build/release
```

The hybrid ISO and evidence go under `os/build/release`. The image starts PA OS Core through systemd and opens the workspace with greetd, Cage, and Chromium. It contains a Python wheelhouse, the pinned PlatformIO platform and toolchain, and the bundled board and module profiles. The image build runs offline firmware checks in a separate network namespace.

The default Live entry recognizes an ext4 volume labeled `pa-os-data`. Its `persistence.conf` maps `/home` and the NetworkManager connection directory. The verification script creates and uses a dedicated regular-file disk image for its test. For a physical USB, prepare a persistence volume separately and confirm its target before writing any disk. [Live verification](docs/iso-verification.md) · [Workspace recovery](docs/storage.md)

## Source layout and verification

- `src/app` contains the Angular workspace and its visual rule editor.
- `engine/boards.json` contains board capabilities, excluded pins, and flash profiles.
- `engine/modules` contains individual manifests and compiled-in C++ drivers.
- `engine/project.py` assigns GPIOs, validates projects, and generates firmware. `engine/runtime.cpp` evaluates rules and handles the serial configuration protocol.
- `engine/server.py` provides the loopback HTTP service, SQLite persistence, serial I/O, and background build and upload jobs.
- `os` contains the Debian Live build configuration and kiosk launcher.

Use `python -m unittest discover -s tests` for the project engine checks and `npm run build` to verify the Angular bundle. The current acceptance status records which Linux, USB and hardware checks have run. [Implementation status](IMPLEMENTATION_STATUS.md)

[Architecture and decisions](docs/architecture.md) · [Engineering contracts and package SDK](docs/contracts.md) · [Implementation status and backlog](docs/status.md)

[Performance measurements](docs/performance.md) · [License](LICENSE) · [Third-party components](docs/third-party.md)

[Implementation status](IMPLEMENTATION_STATUS.md) · [Offline scenario packages](docs/scenario-packages.md)

[Debian ISO build and verification](docs/iso-verification.md)

[Hardware expansion](docs/hardware-expansion.md) · [GPS profile](docs/gps.md) · [Expert IDE](docs/ide.md)
