#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
using esp_timer_handle_t = void *;
using portMUX_TYPE = int;
constexpr int SENSE = 25, ACTIVE_HIGH = 0, DEBOUNCE_MS = 25, LONG_PRESS_MS = 800, CLICK_WINDOW_MS = 300;
constexpr int LOW = 0, HIGH = 1, INPUT = 0, ESP_OK = 0, portMUX_INITIALIZER_UNLOCKED = 0;
int signalLevel = HIGH;
int64_t testTime = 0;
int digitalRead(int) { return signalLevel; }
int64_t esp_timer_get_time() { return testTime; }
void portENTER_CRITICAL(portMUX_TYPE *) {}
void portEXIT_CRITICAL(portMUX_TYPE *) {}
void pinMode(int, int) {}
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
namespace button
{
#include "../engine/modules/tactile-button/driver.inc"
}
void tick(int milliseconds, int level)
{
    signalLevel = level;
    testTime = int64_t(milliseconds) * 1000;
    button::sampleButton(nullptr);
}
int main()
{
    button::init();
    tick(0, HIGH);
    tick(10, LOW);
    tick(20, HIGH);
    tick(30, LOW);
    tick(54, LOW);
    assert(button::read() == 0 && button::read_press() == 0);
    tick(55, LOW);
    assert(button::read() == 1 && button::read_press() == 1 && button::read_press() == 0);
    tick(100, HIGH);
    tick(125, HIGH);
    assert(button::read() == 0 && button::read_release() == 1);
    tick(424, HIGH);
    assert(button::read_short_press() == 0);
    tick(425, HIGH);
    assert(button::read_short_press() == 1 && button::read_click_count() == 1);
    tick(500, LOW);
    tick(525, LOW);
    tick(600, HIGH);
    tick(625, HIGH);
    tick(700, LOW);
    tick(725, LOW);
    tick(800, HIGH);
    tick(825, HIGH);
    tick(1125, HIGH);
    assert(button::read_double_press() == 1 && button::read_click_count() == 2);
    assert(button::read_short_press() == 0);
    tick(1200, LOW);
    tick(1225, LOW);
    tick(2025, LOW);
    assert(button::read_long_press() == 1 && button::read_long_press() == 0);
    assert(button::read_held_ms() == 800);
    tick(2100, HIGH);
    tick(2125, HIGH);
    tick(2500, HIGH);
    assert(button::read_short_press() == 0 && button::read_click_count() == 0);
    assert(button::read_held_ms() == 0);
    for (int i = 0; i < 3; ++i)
    {
        tick(2600 + i * 200, LOW);
        tick(2625 + i * 200, LOW);
        tick(2700 + i * 200, HIGH);
        tick(2725 + i * 200, HIGH);
    }
    tick(3425, HIGH);
    assert(button::read_triple_press() == 1 && button::read_click_count() == 3);
    assert(button::read_toggled() == 1);
    puts("Button production driver debounce, press/release, short/double/long and event consumption passed.");
}
