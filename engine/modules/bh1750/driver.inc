bool ready = false;
unsigned long started = 0;

void init() {
    Wire.begin(SDA_PIN, SCL_PIN, 100000);
    Wire.beginTransmission(0x23);
    Wire.write(0x10);
    ready = Wire.endTransmission() == 0;
    started = millis();
}

float read() {
    if (!ready || millis() - started < 180 || Wire.requestFrom(0x23, 2) != 2) return NAN;
    unsigned int high = Wire.read();
    unsigned int low = Wire.read();
    return ((high << 8) | low) / 1200.0f;
}
