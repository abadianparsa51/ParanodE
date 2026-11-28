bool ready = false;
void init() {
    Wire.begin(SDA_PIN, SCL_PIN, 100000);
    Wire.beginTransmission(0x53);
    Wire.write(0x00);
    if (Wire.endTransmission(false) || Wire.requestFrom(0x53, 1) != 1 || Wire.read() != 0xe5) return;
    Wire.beginTransmission(0x53);
    Wire.write(0x2d);
    Wire.write(0x08);
    ready = Wire.endTransmission() == 0;
}
float read() {
    if (!ready) return NAN;
    Wire.beginTransmission(0x53);
    Wire.write(0x32);
    if (Wire.endTransmission(false) || Wire.requestFrom(0x53, 6) != 6) return NAN;
    int16_t axes[3];
    for (auto &axis : axes) {
        int lo = Wire.read();
        axis = lo | (Wire.read() << 8);
    }
    float x = axes[0], y = axes[1], z = axes[2];
    return sqrtf(x*x + y*y + z*z) / 256.0f;
}
