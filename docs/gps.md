# NEO-6M GPS

The bundled NEO-6M / NEO-6MV2 profile uses receive-only UART1 and NMEA RMC/GGA. GPS Studio reports coordinates, altitude, speed, heading, UTC, satellites, HDOP and fix quality. Named channels are available to Scenario Studio, Simulation Studio and Display Designer.

## Wiring and setup

1. Verify that the exact carrier supports 3.3 V at its VCC input and a 3.3 V-safe UART TX level. Use the carrier's labels and documentation to identify VCC, GND, and TX. The bare NEO-6M operates from 2.7 to 3.6 V and the datasheet specifies 67 mA maximum supply current for supply sizing. The PA OS profile reserves 75 mA as a design allowance. [u-blox NEO-6 data sheet](https://content.u-blox.com/sites/default/files/products/documents/NEO-6_DataSheet_%28GPS.G6-HW-09005%29.pdf)
2. Add **NEO-6M GPS** in Module Store. Connect VCC to the validated 3.3 V rail, GND to the common ground, and the GPS TX pin to the ESP32 GPIO displayed for its TX signal. Leave the GPS RX pin unconnected. Confirm these checks in Wiring Studio before flashing.
3. Select the baud rate that matches the receiver. Factory NEO-6M UART uses 9600 baud, eight data bits, no parity, and one stop bit. If the receiver was reconfigured, select its rate and ensure RMC output is enabled. Changing the PA OS UART baud requires a compatible firmware image. [u-blox NEO-6 data sheet](https://content.u-blox.com/sites/default/files/products/documents/NEO-6_DataSheet_%28GPS.G6-HW-09005%29.pdf)

The driver accepts checksum-valid GP/GN RMC and GGA sentences. RMC supplies position, speed, course and UTC time. GGA adds altitude, satellites, HDOP and fix quality. A void or stale fix makes position-dependent channels unavailable after three seconds. UTC seconds is also exposed as a numeric channel. [u-blox 6 receiver protocol](https://content.u-blox.com/sites/default/files/products/documents/u-blox6_ReceiverDescrProtSpec_%28GPS.G6-SW-10018%29_Public.pdf)

Enable the geofence in Wiring Studio and enter its centre in millionths of a degree and its radius in metres. The inside-geofence channel uses the measured position and spherical distance. It is unavailable until enabled and a fresh valid fix exists. Fix-acquired and fix-lost channels emit a one-sample event when validity changes. The first valid fix counts as acquired; loss includes stale or invalid reception. Scenario holds can extend an event's action.

GPS Studio exports topology-scoped serial observations recorded in the workspace database. The history includes runtime revision and device identity when reported. Backups preserve this history. The simulator accepts explicit driver-output inputs for each channel, including event pulses. It does not synthesize GPS reception or electrical behavior.

## Verification

Run the Python engine suite and compile `tests/gps_rmc.cpp` as a native C++17 program to exercise the production parser with fixture sentences. For bench acceptance, flash a supported ESP32, connect the documented receiver, and observe Live Monitor while acquiring a fix with a clear view of the sky. Check a stationary fix, then remove GPS TX and verify that the speed becomes unavailable. Record the exact carrier, wiring, baud, and observed telemetry.


## Recorded replay and motion channels

Load recorded replay in GPS Studio to play, pause, seek or accelerate the current topology's last 1,000 observations. A local projected route needs no map service; missing fixes, time gaps, identity/revision changes and implausible jumps split the route. Replay never controls connected hardware. Export retains the original measured records.

`moving`, `movement_started`, `movement_stopped`, `distance` and `distance_event` are named runtime channels usable in conditions, simulation and metric widgets. Configure movement speed in cm/s, minimum distance step in cm and distance event interval in metres. Distance integrates consecutive sampled RMC positions, ignores noise and impossible jumps, pauses across invalid/stale fixes and caps at 1,000,000 m. It resets on reboot. This is a sampled GPS estimate, not a calibrated odometer. Replay derives the same kinds of events from stored host observations and the current settings; its sampling can differ from the firmware loop. Lost data clears availability rather than generating a stop event.
