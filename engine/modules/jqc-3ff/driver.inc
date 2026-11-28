bool energized = false;
void init() {
    digitalWrite(IN, LOW);
    pinMode(IN, OUTPUT);
}
void drive(bool enabled, float) {
    digitalWrite(IN, enabled ? HIGH : LOW);
    energized = enabled;
}
float status() { return energized; }
