float cellVoltage = NAN;
bool cellSeen = false;
unsigned long cellSeenAt = 0;

bool word(uint8_t address, uint16_t &value) {
    Wire.beginTransmission(0x36);
    Wire.write(address);
    if (Wire.endTransmission(false) || Wire.requestFrom(0x36, 2) != 2) return false;
    const int high = Wire.read(), low = Wire.read();
    if (high < 0 || low < 0) return false;
    value = uint16_t((high << 8) | low);
    return true;
}

void init() { Wire.begin(SDA_PIN, SCL_PIN, 100000); }

float read() {
    cellVoltage = NAN;
    uint16_t version, voltage, soc;
    if (!word(0x08, version) || (version & 0xfff0) != 0x0010) {
        cellSeen = false;
        return NAN;
    }
    if (!cellSeen) { cellSeen = true; cellSeenAt = millis(); }
    if (millis() - cellSeenAt < 1000 || !word(0x02, voltage) || !word(0x04, soc)) return NAN;
    const float volts = voltage * 0.000078125f;
    const float percent = soc / 256.0f;
    if (volts > 5.12f || percent > 100) return NAN;
    cellVoltage = volts;
    return percent;
}

float read_voltage() { return cellVoltage; }
