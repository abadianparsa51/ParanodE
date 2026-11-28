float angle = 0;
int direction = 1;
unsigned long lastMove = 0;
void init() {
    ledcSetup(CHANNEL, 50, 16);
    ledcAttachPin(PWM, CHANNEL);
    ledcWrite(CHANNEL, 0);
}
void drive(bool enabled, float limit) {
    if (!enabled) {
        angle = 0;
        direction = 1;
        ledcWrite(CHANNEL, 0);
        return;
    }
    if (millis() - lastMove < 20) return;
    lastMove = millis();
    angle = constrain(angle + direction * 2.0f, 0.0f, limit);
    if (angle >= limit) direction = -1;
    if (angle <= 0) direction = 1;
    // Conservative pulse widths for generic SG90 units.
    ledcWrite(CHANNEL, (1000 + angle * (1000.0f / 180)) * 65535.0f / 20000);
}
float status() { return angle; }
