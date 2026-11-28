# Development measurements

The v0.4 clean-build check is `python -m tools.reproducibility`. It creates two separate build directories and compares complete application images. The Windows results and original differing byte ranges are recorded in [implementation status](../IMPLEMENTATION_STATUS.md).

Measured on the Windows development host with an Intel Core i5-6600, Python 3.10.0, and Node.js 22.20.0. The project was Proximity LED. Toolchain dependencies were already installed.

| Measurement | Observed |
| --- | --- |
| Project validation | 0.533 ms |
| Firmware composition | 1.221 ms |
| 2.8 s logical simulation | 0.643 ms |
| ESP32 PlatformIO build via the local service | 20.30 s |
| ESP32 application flash use | 287,505 of 1,310,720 bytes |
| ESP32 static RAM reported by PlatformIO | 23,752 of 327,680 bytes |
| Angular initial production bundle | 308.19 kB raw, 84.44 kB estimated transfer |

Core figures are the median per operation across five batches of 500. Rerun with `python -m tools.benchmark`. The firmware figures are build-tool measurements. Boot duration, idle OS memory, runtime latency, telemetry reliability, and power-cycle recovery require OS or physical-device testing.
