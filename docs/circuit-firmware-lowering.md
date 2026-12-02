# Native circuit firmware lowering

`engine/circuit_lowering.py` resolves declared nets and breadboard conductors into the existing checked ESP32 firmware backend. It does not allocate substitute GPIOs for missing native connections. Source graph and legacy wiring are preserved; generated GPIO assignments come from the graph.

Supported: directly wired bundled modules, one instance per profile using its existing stable identity, input/output/ADC/PWM/I2C signals with compatible board pins, explicit board 3V3/GND supply and declared breadboard conductors. The established allocation, I2C, package, power, GPIO restriction and scenario checks still apply after conversion. Configurable GPIO direction is derived from the connected signal before rechecking electrical connectivity.

Unsupported cases fail explicitly: passive/ideal models, arbitrary instance identities, onboard modules, protocols without a lowering contract, missing/ambiguous GPIOs, supply substitution and resistor/driver/level-shifter networks requiring additional engineering models. Confirming an old mitigation notice cannot bypass this boundary.

The returned electrical evidence remains `physical_verified: false`. Firmware compilation verifies generated code only; flashing and physical verification retain their existing separate gates.

Tests: `python -m unittest discover -s tests -p test_circuit_lowering.py`. Actual BH1750 ESP32 compilation PASS. Canonical project revision 1, semantic/source identities, source, build log and three image hashes are retained under `.work/releases/master/native-lowering`. The firmware image is 308032 bytes. The initial manual repository-path attempt failed on Windows `&` handling; successful acceptance reused the backend's established system-temp compilation approach. Physical hardware and ARM64 OS acceptance remain NOT_VERIFIED.
