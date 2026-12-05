#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

using uart_port_t = int;
using portMUX_TYPE = int;
constexpr int MOVEMENT_SPEED_CMS = 50, DISTANCE_STEP_M = 10, DISTANCE_NOISE_CM = 300;
constexpr int UART_NUMBER = 1, GPS_BAUD = 9600, TX = 25;
constexpr int GEOFENCE_ENABLED = 1, GEOFENCE_LAT = 48117300, GEOFENCE_LON = 11516667, GEOFENCE_RADIUS = 100;
constexpr int UART_PIN_NO_CHANGE = -1, ESP_OK = 0, pdPASS = 1;
constexpr int UART_DATA_8_BITS = 8, UART_PARITY_DISABLE = 0, UART_STOP_BITS_1 = 1;
constexpr int UART_HW_FLOWCTRL_DISABLE = 0, UART_SCLK_APB = 0;
constexpr int portMUX_INITIALIZER_UNLOCKED = 0;
struct uart_config_t
{
    int baud_rate, data_bits, parity, stop_bits, flow_ctrl, source_clk;
};
struct
{
    void println(const char *) { assert(false && "GPS initialization failed"); }
    template <typename... Args>
    void printf(const char *, Args...) {}
} Serial;
uint32_t testTime = 0;
uint32_t millis() { return testTime; }
void portENTER_CRITICAL(portMUX_TYPE *) {}
void portEXIT_CRITICAL(portMUX_TYPE *) {}
int pdMS_TO_TICKS(int ms) { return ms; }
void vTaskDelay(int) {}
int uart_read_bytes(uart_port_t, void *, size_t, int) { return 0; }
bool uart_is_driver_installed(uart_port_t port)
{
    assert(port == 1);
    return false;
}
int uart_param_config(uart_port_t port, uart_config_t *config)
{
    assert(port == 1 && config->baud_rate == 9600 && config->data_bits == 8 && config->stop_bits == 1);
    return ESP_OK;
}
int uart_set_pin(uart_port_t port, int tx, int rx, int rts, int cts)
{
    assert(port == 1 && rx == 25 && tx == UART_PIN_NO_CHANGE && rts == tx && cts == tx);
    return ESP_OK;
}
int uart_driver_install(uart_port_t port, int rxBuffer, int txBuffer, int queue, void *, int)
{
    assert(port == 1 && rxBuffer > 0 && txBuffer == 0 && queue == 0);
    return ESP_OK;
}
void uart_driver_delete(uart_port_t) { assert(false && "GPS task initialization failed"); }
int xTaskCreate(void (*task)(void *), const char *, int, void *, int, void *)
{
    assert(task != nullptr);
    return pdPASS;
}

namespace gps
{
#include "../engine/modules/neo-6m/driver.inc"
}

std::string frame(const std::string &body)
{
    unsigned checksum = 0;
    for (unsigned char byte : body)
        checksum ^= byte;
    char trailer[6];
    snprintf(trailer, sizeof(trailer), "*%02X\r\n", checksum);
    return "$" + body + trailer;
}

int feed(gps::RmcReader &reader, const std::string &text, float &value)
{
    int accepted = 0;
    for (char byte : text)
        if (reader.push(byte, value))
            ++accepted;
    return accepted;
}

int main()
{
    gps::Fix observation;
    bool rmc;
    char rmcLine[] = "GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6A";
    assert(gps::decodeFix(rmcLine, observation, rmc));
    assert(rmc && observation.valid && fabs(observation.latitude - 48.1173) < 0.000001);
    assert(fabs(observation.longitude - 11.5166667) < 0.000001);
    assert(!strcmp(observation.utc, "12:35:19"));
    char ggaLine[] = "GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,*47";
    assert(gps::decodeFix(ggaLine, observation, rmc));
    assert(!rmc && observation.quality == 1 && observation.satellites == 8);
    assert(fabs(observation.altitude - 545.4) < 0.001);
    char corrupt[] = "GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,*00";
    assert(!gps::decodeFix(corrupt, observation, rmc));
    char metricRmc[] = "GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6A";
    assert(gps::decodeFix(metricRmc, gps::rmcFix, rmc));
    char metricGga[] = "GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,*47";
    assert(gps::decodeFix(metricGga, gps::ggaFix, rmc));
    gps::receivedData = true;
    gps::dataAt = gps::rmcAt = gps::ggaAt = testTime = 100;
    assert(gps::read_fix() == 1);
    assert(gps::read_geofence() == 1);
    gps::rmcFix.longitude += 0.01;
    assert(gps::read_geofence() == 0);
    gps::rmcFix.longitude -= 0.01;
    assert(gps::read_fix_acquired() == 1 && gps::read_fix_acquired() == 0);
    assert(gps::read_fix_lost() == 0);
    assert(fabs(gps::read_altitude() - 545.4f) < 0.01);
    assert(gps::read_satellites() == 8);
    assert(gps::read_utc() == 45319);
    gps::rmcFix.valid = false;
    assert(gps::read_fix() == 0 && std::isnan(gps::read_latitude()));
    assert(std::isnan(gps::read_geofence()));
    assert(gps::read_fix_lost() == 1 && gps::read_fix_lost() == 0);
    testTime = 3100;
    assert(std::isnan(gps::read_fix()));
    gps::init();
    gps::RmcReader reader;
    float value = 0;
    const char *example = "$GPRMC,083559.00,A,4717.11437,N,00833.91522,E,0.004,77.52,091202,,,A*57\r\n";
    assert(feed(reader, std::string(example).substr(0, 20), value) == 0);
    assert(feed(reader, std::string(example).substr(20), value) == 1);
    assert(std::fabs(value - 0.00205778f) < 0.000001f);
    assert(feed(reader, "$GPRMC,083559.00,A,4717.11437,N,00833.91522,E,1.004,77.52,091202,,,A*57\r\n", value) == 0);
    assert(feed(reader, frame("GPRMC,083559.00,V,,,,,,,091202,,,N"), value) == 1 && std::isnan(value));
    assert(feed(reader, frame("GPRMC,083559.00,A,4717.11437,N,00833.91522,E,,,091202,,,A"), value) == 1 && std::isnan(value));
    assert(feed(reader, frame("GNRMC,083559.00,A,4717.11437,N,00833.91522,E,0,,091202,,,A"), value) == 1 && value == 0);
    assert(feed(reader, frame("GPRMC,083559.00,A,4717.11437,N,00833.91522,E,1e3,,091202,,,A"), value) == 0);
    assert(feed(reader, frame("GPRMC,083559.00,A,4717.11437,N,00833.91522,E,9999,,091202,,,A"), value) == 0);
    assert(feed(reader, "$" + std::string(150, 'x') + example, value) == 1);

    assert(std::isnan(gps::read()));
    gps::publish(value, UINT32_MAX - 1500);
    testTime = 1498;
    assert(gps::read() == value);
    testTime = 1499;
    assert(std::isnan(gps::read()));
    testTime = 1498;
    assert(std::isnan(gps::read()));
    gps::publish(NAN, testTime);
    assert(std::isnan(gps::read()));
    gps::rmcFix.valid = true;
    gps::rmcFix.latitude = 0;
    gps::rmcFix.longitude = 0;
    gps::rmcAt = 10000;
    gps::sampleMotion(1);
    assert(gps::read_moving() == 1 && gps::read_movement_started() == 1);
    gps::sampleMotion(1);
    assert(gps::read_movement_started() == 0);
    gps::rmcAt = 11000;
    gps::rmcFix.longitude = 0.0001;
    gps::sampleMotion(1);
    assert(gps::read_distance() > 11 && gps::read_distance() < 12 && gps::read_distance_event() == 1);
    gps::sampleMotion(0);
    assert(gps::read_movement_stopped() == 1 && gps::read_distance_event() == 0);
    const float savedDistance = gps::read_distance();
    gps::sampleMotion(NAN);
    assert(std::isnan(gps::read_distance()));
    gps::rmcAt = 20000;
    gps::rmcFix.longitude = 1;
    gps::sampleMotion(1);
    assert(gps::read_distance() == savedDistance);
    gps::rmcAt = 21000;
    gps::rmcFix.longitude = 2;
    gps::sampleMotion(1);
    assert(gps::read_distance() == savedDistance);
    puts("GPS tests passed: RMC framing, checksum, validity, conversion, stale timeout and RX-only UART");
}
