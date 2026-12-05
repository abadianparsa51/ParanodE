#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <map>
#include <vector>
using std::fabsf;
unsigned long clockMs = 0;
unsigned long millis() { return clockMs; }
struct MockWire
{
    std::map<int, uint16_t> registers;
    std::vector<uint8_t> tx;
    int cursor = 0, address = 0;
    bool fail = false;
    void begin(int, int, int) {}
    void beginTransmission(int) { tx.clear(); }
    void write(uint8_t v) { tx.push_back(v); }
    void write(const uint8_t *v, size_t n) { tx.insert(tx.end(), v, v + n); }
    int endTransmission(bool = true)
    {
        if (fail)
            return 1;
        if (tx.size() == 1)
            address = tx[0];
        if (tx.size() == 3)
            registers[tx[0]] = uint16_t(tx[1] << 8 | tx[2]);
        return 0;
    }
    int requestFrom(int, int)
    {
        cursor = 0;
        return fail ? 0 : 2;
    }
    int read() { return cursor++ == 0 ? registers[address] >> 8 : registers[address] & 255; }
} Wire;
namespace ina
{
    constexpr int SDA_PIN = 21, SCL_PIN = 22, SHUNT_MICROOHMS = 100000, GAIN_PERMILLE = 1000;
#include "../engine/modules/ina219-adafruit/driver.inc"
}
namespace gauge
{
    constexpr int SDA_PIN = 21, SCL_PIN = 22;
#include "../engine/modules/max17048-adafruit/driver.inc"
}
namespace oled
{
    constexpr int SDA_PIN = 21, SCL_PIN = 22;
#include "../engine/modules/ssd1306-adafruit-326/driver.inc"
}
int main()
{
    ina::init();
    Wire.registers[2] = (3000 << 3) | 2;
    Wire.registers[1] = 10000;
    assert(std::abs(ina::read() - 1.0f) < 0.001f);
    assert(std::abs(ina::read_voltage() - 12) < 0.001f);
    assert(std::abs(ina::read_power() - 12) < 0.001f);
    Wire.registers[1] = uint16_t(-10000);
    assert(ina::read() == -1);
    assert(std::abs(ina::read_power() + 12) < 0.001f);
    Wire.registers[2] |= 1;
    assert(std::isnan(ina::read()) && std::isnan(ina::read_voltage()));
    Wire.fail = true;
    assert(std::isnan(ina::read()));
    Wire.fail = false;
    assert(std::isnan(ina::read()));
    Wire.registers[2] = (3000 << 3) | 2;
    assert(ina::read() == -1);
    Wire.registers[8] = 0x11;
    Wire.registers[2] = 51200;
    Wire.registers[4] = 50 * 256;
    gauge::init();
    assert(std::isnan(gauge::read()));
    clockMs = 1000;
    assert(gauge::read() == 50);
    assert(gauge::read_voltage() == 4);
    Wire.registers[4] = 101 * 256;
    assert(std::isnan(gauge::read()));
    assert(std::isnan(gauge::read_voltage()));
    Wire.fail = true;
    assert(std::isnan(gauge::read()));
    Wire.fail = false;
    assert(std::isnan(gauge::read()));
    clockMs = 2000;
    Wire.registers[4] = 50 * 256;
    assert(gauge::read() == 50);
    oled::init();
    assert(oled::status() == 0);
    oled::fillScreen(0);
    oled::rectangle(0, 0, 1, 1, 65535);
    assert(oled::framebuffer[0] == 1);
    oled::rectangle(0, 0, 0, 0, 0);
    assert(oled::framebuffer[0] == 1);
    oled::fillScreen(0);
    oled::drawLine(0, 0, 3, 3, 65535);
    assert((oled::framebuffer[0] & 1) && (oled::framebuffer[1] & 2) && (oled::framebuffer[2] & 4));
    oled::fillScreen(0);
    oled::drawRect(0, 0, 3, 3, 65535, false);
    assert(oled::framebuffer[0] == 7 && oled::framebuffer[1] == 5 && oled::framebuffer[2] == 7);
    oled::fillScreen(0);
    oled::drawEllipse(0, 0, 8, 8, 65535, true);
    assert(oled::framebuffer[4] != 0);
    oled::fillScreen(0);
    oled::drawText("A", 0, 0, 65535, 1, 1);
    assert(oled::framebuffer[0] || oled::framebuffer[1]);
    oled::fillScreen(0);
    oled::drawText("A", 0, 0, 65535, 1, 2);
    assert(oled::framebuffer[0] || oled::framebuffer[1]);
    oled::drive_invert(true, 1);
    assert(oled::status_invert() == 1);
    oled::drive_invert(false, 1);
    assert(oled::status_invert() == 0);
    oled::drive_blank(true, 1);
    assert(oled::status_blank() == 1);
    oled::drive_blank(false, 1);
    assert(oled::status_blank() == 0);
    oled::drive_screen(true, 2);
    assert(oled::status_screen() == 2);
    oled::drive_screen(false, 2);
    assert(std::isnan(oled::status_screen()));
    oled::drive(true, 75);
    assert(oled::status() == 75);
    oled::drive(false, 75);
    assert(oled::status() == 0);
    Wire.fail = true;
    oled::drive(true, 75);
    assert(std::isnan(oled::status()));
    Wire.fail = false;
    oled::drive(true, 75);
    assert(oled::status() == 75);
}
