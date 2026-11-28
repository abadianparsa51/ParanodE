# Proximity LED commissioning

This is the first reference project. It uses the ESP32 DevKit V1 30-pin profile, HC-SR04, a low-current red LED, and a 330 Ω series resistor. The HC-SR04 also needs a 1 kΩ and 1.5 kΩ resistor divider for ECHO. Use a low-voltage bench circuit.

Open **Commissioning** for the guided checklist, USB scan, live serial observations, and evidence export. A first-time board needs the current firmware flashed before its module checks can report anything.

1. Create **Proximity LED** from the workspace templates. Confirm the board model and port in Board Manager.
2. Unplug power before wiring. Connect the sensor to the board's appropriate 5 V supply and common ground. Connect TRIG to the allocated output only after confirming the sensor module accepts a 3.3 V trigger.
3. Build the ECHO resistor divider as shown in Wiring Studio. The GPIO connects to the junction, with 1 kΩ back to ECHO and 1.5 kΩ to common ground. Check the resulting voltage under the actual supply conditions.
4. Connect the allocated LED GPIO to the 330 Ω series resistor, then to the LED anode. Connect the cathode to board ground. Review the power and signal paths, then record both wiring confirmations.
5. In Simulation Studio, run the example inputs. The expected LED command starts off, turns on for a sample inside the threshold, and turns off after the hold interval when samples stop matching.
6. In Deploy Center, run **Compile firmware**. Confirm the image and build manifest are available. Then use **Flash firmware** for a new board. Record the verified runtime identity and configuration revision.
7. In Commissioning, connect the serial monitor and check that the reported topology and scenario match. Use **Pulse LED for 500 ms** with the LED already off. The acknowledgment confirms the firmware accepted the pulse. Observe the LED directly. Then test objects beyond and within the threshold and remove them. Check that the LED releases and a missing echo clears the previous reading.
8. Change the distance threshold and select **Apply changes**. Check for a configuration acknowledgment without a new build when the topology is unchanged.
9. Compare a stationary reference distance with a stable reported reading. Set the correction in **Sensor calibration**. Add the difference to any offset already applied, verify with a second reference, and use **Apply changes** explicitly.
10. Power-cycle and reconnect. Check the reported revision. Reapply a previously verified configuration in Deploy Center and confirm its reported revision. Disconnect only the data link while maintaining appropriate power and verify independent behavior. Export the project and restore it in a separate project.

Download **Export evidence** in Commissioning. Add the board model, measured ECHO-node voltage, reference and observed distances, expected and observed LED states and release timings, and independent operation results. The export contains serial reports and revision hashes. Physical measurements remain operator evidence. [Espressif GPIO and boot-strapping guidance](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32/schematic-checklist.html)
