void init() {
    pinMode(SENSE, INPUT);
    analogReadResolution(12);
    analogSetPinAttenuation(SENSE, ADC_11db);
}
float read() {
    if (analogRead(SENSE) >= 4090) return NAN;
    const uint32_t millivolts = analogReadMilliVolts(SENSE);
    if (millivolts >= 3000) return NAN;
    const float volts = millivolts * 0.001f * (1.0f + float(UPPER_OHMS) / LOWER_OHMS) * GAIN_PERMILLE / 1000.0f;
    return volts <= MAXIMUM_MV * 0.001f ? volts : NAN;
}
