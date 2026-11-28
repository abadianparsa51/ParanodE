bool active = false;

void init() {
    digitalWrite(ANODE, LOW);
    pinMode(ANODE, OUTPUT);
}

void drive(bool enabled, float) {
    digitalWrite(ANODE, enabled ? HIGH : LOW);
    active = enabled;
}

float status() { return active ? 1.0f : 0.0f; }
