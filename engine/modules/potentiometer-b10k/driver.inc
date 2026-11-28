float filtered = NAN;

void init() {
    pinMode(WIPER, INPUT);
    analogReadResolution(12);
    analogSetPinAttenuation(WIPER, ADC_11db);
}

float read() {
    const int raw = analogRead(WIPER);
    float value = constrain((raw - MIN_COUNT) * 100.0f / (MAX_COUNT - MIN_COUNT), 0.0f, 100.0f);
    if (INVERTED) value = 100.0f - value;
    constexpr float history = SMOOTHING / 100.0f;
    filtered = isfinite(filtered) ? filtered * history + value * (1.0f - history) : value;
    if (filtered < DEAD_ZONE) return 0.0f;
    if (filtered > 100 - DEAD_ZONE) return 100.0f;
    return filtered;
}
