float loadVoltage = NAN, loadPower = NAN, shuntMillivolts = NAN;
bool configured = false;

bool word(uint8_t address, uint16_t &value) {
    Wire.beginTransmission(0x40);
    Wire.write(address);
    if (Wire.endTransmission(false) || Wire.requestFrom(0x40, 2) != 2) return false;
    const int high = Wire.read(), low = Wire.read();
    if (high < 0 || low < 0) return false;
    value = uint16_t((high << 8) | low);
    return true;
}

bool configure() {
    Wire.beginTransmission(0x40);
    Wire.write(0);
    Wire.write(0x39);
    Wire.write(0x9f);
    if (Wire.endTransmission()) return false;
    uint16_t configuration;
    return word(0, configuration) && configuration == 0x399f;
}

void init() {
    Wire.begin(SDA_PIN, SCL_PIN, 100000);
    configured = configure();
}

float read() {
    loadVoltage = loadPower = shuntMillivolts = NAN;
    if (!configured) { configured = configure(); return NAN; }
    uint16_t bus, shunt;
    if (!word(2, bus) || !word(1, shunt)) { configured = false; return NAN; }
    if (!(bus & 2) || (bus & 1)) return NAN;
    const float volts = (bus >> 3) * 0.004f;
    const int signedShunt = shunt < 0x8000 ? int(shunt) : int(shunt) - 65536;
    const float current = signedShunt * (10.0f / SHUNT_MICROOHMS) * (GAIN_PERMILLE / 1000.0f);
    if (volts > 26 || abs(signedShunt) > 32000 || fabsf(current) > 3.2f) return NAN;
    loadVoltage = volts;
    shuntMillivolts = signedShunt * 0.01f;
    loadPower = volts * current;
    return current;
}
float read_voltage() { return loadVoltage; }
float read_power() { return loadPower; }
float read_shunt() { return shuntMillivolts; }
