# Hardware expansion

All module profiles reuse GPIO allocation, electrical approvals, scenario compilation, simulation and verified deployment. Confirm the exact carrier and its labels before wiring. Hardware settings alter topology and invalidate affected approvals. Simulations do not establish electrical safety or physical acceptance.

## Existing controls and TFT

- NEO-6M / NEO-6MV2 uses receive-only UART with a confirmed 3.3 V-compatible carrier and configurable baud. GPS metrics, geofence, fix events and history are described in [GPS](gps.md).
- The tactile button requires an external bias resistor, selectable active level, debounce and click timing. Its named channels expose press/release, short/long/double and click count. Confirm wiring before deployment.
- The linear 10 kOhm potentiometer uses ADC1 and 3V3/GND only. Calibrated minimum/maximum counts, inversion, smoothing and endpoint dead zone affect the position percentage. It does not measure supply voltage.
- Adafruit 358 ST7735R is a 128 x 160 SPI TFT with PWM backlight, status color, sleep on release, saved screen selection and Designer text/metric/icon/image widgets. Verify the exact panel, LITE connection and 3V3 compatibility; leave unused microSD signals disconnected.
- The Button and Knob LED and Smart GPS Display templates exercise these paths. Compile before connecting hardware, confirm the wiring checks and explicitly flash when topology changes. Apply requires a matching runtime acknowledgment.

## Power measurement and OLED variants

- `ina219-adafruit`: Adafruit INA219, R100 0.1 Ohm shunt, address 0x40. Reads signed current in A, load-side voltage in V, computed W and shunt mV. Shunt and gain calibration are bounded and invalidate previous electrical approvals. Logic stays at 3.3 V; sensed circuits require separate protection and remain within 26 V and +/-3.2 A. Missing I2C responses, overflow and unready conversions produce unavailable readings.
- `max17048-adafruit`: Adafruit MAX17048, address 0x36, protected 1S Li-ion/LiPo with checked connector polarity. Exposes gauge SOC and measured cell voltage; no charging action. Startup/reconnection waits one second, and invalid or missing reads clear the voltage channel.
- `voltage-divider`: positive DC on ADC1, calibrated millivolts, measured upper/lower resistances and resistor tolerance. Declared source maximum including transients is limited to 60 V; worst-case divider output must stay at or below 3.0 V. Saturation and values above the declared source limit are unavailable. Approval requires independent input protection and resistor voltage/power ratings; software cannot verify the physical circuit.
- `ssd1306-adafruit-326`: Adafruit 326 STEMMA QT auto-reset revision, SSD1306 128 x 64 at 0x3D. Shows a default status border or Designer screens, controls contrast, blanks at zero and sleeps on RELEASE. It retries after bus failure. Older reset-dependent boards, SH1106 and other addresses require distinct profiles. Designer supports four saved screens, standard/bold/compact text, metrics, images and line/rectangle/ellipse/gauge widgets. OLED colors convert to monochrome by luminance; use a dark background and bright foreground. Both panels expose blank and invert actions with RELEASE restoration. Live preview displays only fresh topology/scenario-matched runtime samples; unavailable samples show ?.

Datasheet references: [INA219](https://www.ti.com/lit/ds/symlink/ina219.pdf), [MAX17048](https://www.analog.com/media/en/technical-documentation/data-sheets/max17048-max17049.pdf), [Adafruit 326](https://www.adafruit.com/product/326), [OLED addressing](https://learn.adafruit.com/monochrome-oled-breakouts/circuitpython-usage).

MH-CD42 charging and battery-powered acceptance remain blocked pending exact board revision, circuit and electrical specifications. These sensing profiles do not approve a charger or power path.


## Additional controls and reset

Passive SPST and centre-off SPDT profiles require unpowered dry contacts and external 10 kOhm bias resistors. A rocker with both throws active reports unavailable. The Bourns PEC11R-4215F-S0024 profile requires its documented pinout, three 3V3 pull-ups and contact filtering; it samples slow manual quadrature rotation, reports bounded position/delta and independent direction/push events, and resets counts at boot. [Bourns datasheet](https://www.bourns.com/data/global/pdfs/PEC11R.pdf)

The passive dual-10k joystick uses separate ADC1 inputs with per-axis minimum/centre/maximum calibration, dead zone and inversion; its push switch uses an external 3V3 pull-up. Button gestures include short/double/triple, press/release, long press, held duration and latched toggle. Long presses cancel a pending short-click group. Simulation accepts these named channels through the existing pipeline.

Commissioning offers explicit reset confirmation only for an approved, matching, identified runtime. Reset stops outputs, preserves NVS configuration and requires a flushed nonce acknowledgment, matching identity/revisions and changed boot token after restart. Failure is recorded without claiming a verified reboot. Unsupported older runtimes need an explicit firmware flash. Manual reset uses the exact board's EN/RESET control, never a powered GPIO wired directly to EN. Physical acceptance is separate from native/mocked/browser checks.
