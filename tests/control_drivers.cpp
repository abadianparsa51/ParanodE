#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
using esp_timer_handle_t = void *;
using portMUX_TYPE = int;
constexpr int LOW = 0, HIGH = 1, INPUT = 0, ESP_OK = 0, ADC_11db = 0, portMUX_INITIALIZER_UNLOCKED = 0;
int pins[50] = {}, adc[50] = {};
int64_t clockUs = 0;
int digitalRead(int pin) { return pins[pin]; }
int analogRead(int pin) { return adc[pin]; }
int64_t esp_timer_get_time() { return clockUs; }
void pinMode(int, int) {}
void analogReadResolution(int) {}
void analogSetPinAttenuation(int, int) {}
void portENTER_CRITICAL(portMUX_TYPE *) {}
void portEXIT_CRITICAL(portMUX_TYPE *) {}
struct esp_timer_create_args_t
{
    void (*callback)(void *);
    const char *name;
};
int esp_timer_create(esp_timer_create_args_t *, void **) { return ESP_OK; }
int esp_timer_start_periodic(void *, int) { return ESP_OK; }
struct
{
    void println(const char *) { assert(false); }
} Serial;
namespace rocker
{
    constexpr int LEFT = 10, RIGHT = 11, DEBOUNCE_MS = 25;
#include "../engine/modules/rocker-spdt/driver.inc"
}
namespace encoder
{
    constexpr int A = 12, B = 13, SWITCH = 14, INVERTED = 0, STABLE_US = 1000, DEBOUNCE_MS = 25, LONG_PRESS_MS = 800, CLICK_WINDOW_MS = 300;
#include "../engine/modules/pec11r-4215f-s0024/driver.inc"
}
namespace joystick
{
    constexpr int X = 15, Y = 16, SWITCH = 17, DEAD_ZONE = 5, X_MIN = 0, X_CENTRE = 2048, X_MAX = 4095, Y_MIN = 0, Y_CENTRE = 2048, Y_MAX = 4095, INVERT_X = 0, INVERT_Y = 1;
#include "../engine/modules/joystick-dual10k/driver.inc"
}
void enc(int value)
{
    pins[12] = (value >> 1) & 1;
    pins[13] = value & 1;
    clockUs += 2000;
    encoder::sample(nullptr);
    clockUs += 1000;
    encoder::sample(nullptr);
}
int main()
{
    for (auto &p : pins)
        p = HIGH;
    rocker::init();
    clockUs = 25000;
    rocker::sample(nullptr);
    assert(rocker::read() == 0);
    pins[10] = LOW;
    clockUs = 30000;
    rocker::sample(nullptr);
    clockUs = 55000;
    rocker::sample(nullptr);
    assert(rocker::read() == -1 && rocker::read_changed() == 1);
    pins[11] = LOW;
    clockUs = 60000;
    rocker::sample(nullptr);
    clockUs = 85000;
    rocker::sample(nullptr);
    assert(std::isnan(rocker::read()));
    encoder::init();
    enc(1);
    enc(0);
    enc(2);
    enc(3);
    assert(encoder::read() == 1 && encoder::read_delta() == 1 && encoder::read_delta() == 0);
    assert(encoder::read_clockwise() == 1 && encoder::read_clockwise() == 0);
    enc(2);
    enc(0);
    enc(1);
    enc(3);
    assert(encoder::read() == 0 && encoder::read_counterclockwise() == 1);
    enc(1);
    enc(3);
    assert(encoder::read() == 0);
    enc(0);
    enc(3);
    assert(encoder::read() == 0);
    encoder::position = 1000;
    enc(1);
    enc(0);
    enc(2);
    enc(3);
    assert(encoder::read() == 1000);
    adc[15] = adc[16] = 2048;
    joystick::init();
    assert(joystick::read() == 0 && joystick::read_y() == 0);
    adc[15] = 4095;
    adc[16] = 0;
    assert(joystick::read() == 100 && joystick::read_y() == 100);
    adc[15] = 0;
    assert(joystick::read() == -100);
    puts("Control drivers: rocker fault/debounce, encoder transitions/bounce/saturation and calibrated joystick passed");
}
