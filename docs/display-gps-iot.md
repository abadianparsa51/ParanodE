# Display, GPS and local MQTT

These Studios use native Qt and revision-checked PEE stdio. Save drafts before running operations that consume the saved project. A stale result cannot be used as current evidence.

## Display Designer

Install an existing ST7735R or SSD1306 panel in the project. Add screens and widgets from the library, drag widgets on the panel, and set their properties in the inspector. Use the document editor for exact geometry, scale, background, default screen and other fields. Image import flattens transparency against the screen background and converts to bounded RGB565. The engine validates the combined project image limit.

LVGL adds configurable panel resolution, default or flat theme, charts, indicators and buttons. Bind a button to an installed Boolean source and select its destination screen. Use **Preview controls** to exercise navigation on the host. A current Scenario simulation supplies labeled preview readings. Missing readings remain unavailable. In generated firmware, display button events follow sampled input edges while chart updates run on a 250 ms cadence. Display power and screen-selection commands retain their existing priority and release behavior.

PlatformIO uses the pinned `lvgl/lvgl@9.2.2` dependency. For an offline engineering build, prepare the matching LVGL source and an installed ESP32 toolchain in the existing local PlatformIO environment. Prefer the normal package declaration for distribution and use the exact same version in a vendored build.

## GPS Studio

On a Linux host with gpsd and an authorized receiver, start gpsd through the host's service manager and configure it to expose its native protocol on loopback port 2947. Set `gpsd_device` in the GPS document to the desired path under `/dev`. **Read GPS** reads a receiver report and **Record fix** appends an observation to project-scoped history. **Load route** replays gpsd history or topology-matched firmware telemetry. A missing fix or a discontinuity breaks the route, and geofence transitions are evaluated within each segment.

`polygon` contains 3–32 latitude and longitude pairs. The circular fence comes from NEO-6M hardware settings. The map can include project-owned offline linework. Add `map_lines` to the GPS document as an array of polylines, each an array of latitude and longitude pairs. For example, `"map_lines":[[[51.50,-0.13],[51.51,-0.12]]]`. GPS Studio renders these coordinates locally. Editing map lines retains the acquired route.

Enter coordinate pairs and use **Simulate fence** to exercise the saved fence, **Distance** for the WGS84 distance and heading between the first two pairs, or **Project** for the first pair in the selected EPSG coordinate system. GeographicLib and pyproj/PROJ must be available to the PEE Python environment for those two tools. The fence and offline route operations use local computation.

## Communication and IoT Studio

Install Mosquitto and make Paho MQTT 2 available to the PEE Python environment. Use a configured loopback listener with a broker certificate that matches the saved host. For a credentialed listener, the host operator creates the account with Mosquitto's `mosquitto_passwd` utility in interactive mode and grants the exact topic permissions in the broker configuration. Disable anonymous access for that listener. Provision the private values in the environment that starts the native application:

- `PAOS_MQTT_<ALIAS>_USERNAME` and `PAOS_MQTT_<ALIAS>_PASSWORD` come from the host's private credential configuration.
- `PAOS_MQTT_<ALIAS>_CA_FILE` points to the trusted CA certificate when the broker uses private trust.

Save only the loopback host, port, TLS flag, credential alias and permitted topics in the project. **Verify provisioning** verifies the TLS connection with the provisioned account and confirms that the listener rejects an anonymous attempt. Its revision-bound profile contains the saved settings, client protocol and requested QoS. Broker account creation and rotation remain operator actions.

Queue outbound messages and select an entry for retry. The durable outbox retains messages while the broker is unavailable, enforces retry backoff and removes an entry after a QoS 1 acknowledgement. MQTT QoS 1 can deliver duplicates across an interrupted acknowledgement. Consumers that trigger actions should make those actions idempotent. Stale entries require explicit discard and requeue. **Receive** listens for one message on the selected authorized topic.
