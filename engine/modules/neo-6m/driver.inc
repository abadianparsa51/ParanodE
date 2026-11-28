constexpr auto gpsPort = static_cast<uart_port_t>(UART_NUMBER);
constexpr uint32_t fixTimeoutMs = 3000;
constexpr float metresPerSecondPerKnot = 1852.0f / 3600.0f;

int hexDigit(char value) {
    if (value >= '0' && value <= '9') return value - '0';
    if (value >= 'A' && value <= 'F') return value - 'A' + 10;
    if (value >= 'a' && value <= 'f') return value - 'a' + 10;
    return -1;
}

bool speedFromKnots(const char *field, float &speed) {
    if (*field < '0' || *field > '9') return false;
    bool decimal = false;
    float knots = 0, place = 0.1f;
    for (const char *digit = field; *digit; ++digit) {
        if (*digit >= '0' && *digit <= '9') {
            if (decimal) {
                knots += (*digit - '0') * place;
                place *= 0.1f;
            } else {
                knots = knots * 10 + (*digit - '0');
            }
        } else if (!decimal && *digit == '.' && digit[1]) {
            decimal = true;
        } else {
            return false;
        }
        if (knots * metresPerSecondPerKnot > 500) return false;
    }
    speed = knots * metresPerSecondPerKnot;
    return true;
}

bool decodeRmc(char *line, float &speed) {
    if (strncmp(line, "GPRMC,", 6) && strncmp(line, "GNRMC,", 6)) return false;
    char *star = strchr(line, '*');
    if (!star || strlen(star) != 3) return false;
    const int first = hexDigit(star[1]), second = hexDigit(star[2]);
    if (first < 0 || second < 0) return false;
    unsigned checksum = 0;
    for (const char *cursor = line; cursor < star; ++cursor) checksum ^= static_cast<unsigned char>(*cursor);
    if (checksum != static_cast<unsigned>(first * 16 + second)) return false;
    *star = '\0';

    char *field = line;
    char *status = nullptr;
    for (int number = 0; number <= 7; ++number) {
        char *comma = strchr(field, ',');
        if (!comma) return false;
        *comma = '\0';
        if (number == 2) status = field;
        if (number != 7) field = comma + 1;
    }
    if (!status || (strcmp(status, "A") && strcmp(status, "V"))) return false;
    speed = NAN;
    if (status[0] == 'A' && *field) return speedFromKnots(field, speed);
    return true;
}

struct RmcReader {
    char line[96];
    size_t length = 0;
    bool receiving = false;
    bool carriageReturn = false;

    bool push(char byte, float &speed) {
        if (byte == '$') {
            length = 0;
            receiving = true;
            carriageReturn = false;
        } else if (receiving) {
            if (byte == '\n' && carriageReturn) {
                receiving = false;
                line[length] = '\0';
                return decodeRmc(line, speed);
            }
            if (carriageReturn || (byte != '\r' && (byte < ' ' || byte > '~')) || length >= sizeof(line) - 1) {
                receiving = false;
            } else if (byte == '\r') {
                carriageReturn = true;
            } else {
                line[length++] = byte;
            }
        }
        return false;
    }
};

#include "nmea.inc"
portMUX_TYPE sampleLock = portMUX_INITIALIZER_UNLOCKED;
Fix rmcFix, ggaFix;
uint32_t rmcAt = 0, ggaAt = 0, dataAt = 0;
bool receivedData = false, invalidData = false;
float latestSpeed = NAN;
uint32_t lastRmcMs = 0;

void publish(float speed, uint32_t now) {
    portENTER_CRITICAL(&sampleLock);
    latestSpeed = speed;
    lastRmcMs = now;
    portEXIT_CRITICAL(&sampleLock);
}

void receive(void *) {
    RmcReader reader;
    char frame[128];
    size_t length = 0;
    bool collecting = false;
    char incoming[256];
    for (;;) {
        const int count = uart_read_bytes(gpsPort, incoming, sizeof(incoming), 0);
        for (int i = 0; i < count; ++i) {
            float speed;
            if (reader.push(incoming[i], speed)) publish(speed, millis());
            const char byte = incoming[i];
            if (byte == '$') { length = 0; collecting = true; }
            else if (collecting && byte == '\n') {
                collecting = false;
                if (length && frame[length - 1] == '\r') --length;
                frame[length] = 0;
                const bool relevant = !strncmp(frame, "GPRMC,", 6) || !strncmp(frame, "GNRMC,", 6) ||
                                      !strncmp(frame, "GPGGA,", 6) || !strncmp(frame, "GNGGA,", 6);
                if (relevant) {
                    Fix parsed;
                    bool rmc = false;
                    const bool valid = decodeFix(frame, parsed, rmc);
                    portENTER_CRITICAL(&sampleLock);
                    receivedData = true;
                    dataAt = millis();
                    invalidData = !valid;
                    if (valid && rmc) { rmcFix = parsed; rmcAt = dataAt; }
                    if (valid && !rmc) { ggaFix = parsed; ggaAt = dataAt; }
                    portEXIT_CRITICAL(&sampleLock);
                }
            } else if (collecting) {
                if (length < sizeof(frame) - 1) frame[length++] = byte;
                else collecting = false;
            }
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}

void telemetry() {
    portENTER_CRITICAL(&sampleLock);
    const Fix rmc = rmcFix, gga = ggaFix;
    const uint32_t now = millis();
    const bool freshRmc = rmcAt && uint32_t(now - rmcAt) < fixTimeoutMs;
    const bool freshGga = ggaAt && uint32_t(now - ggaAt) < fixTimeoutMs;
    const bool fresh = receivedData && uint32_t(now - dataAt) < fixTimeoutMs;
    const bool invalid = invalidData;
    portEXIT_CRITICAL(&sampleLock);
    const bool valid = fresh && !invalid && freshRmc && rmc.valid && (!freshGga || gga.valid);
    const char *state = !fresh ? "disconnected" : invalid ? "invalid" : valid ? "valid" : "waiting";
    char latitude[24] = "NA", longitude[24] = "NA", altitude[24] = "NA";
    char speed[24] = "NA", heading[24] = "NA", hdop[24] = "NA";
    if (valid) {
        snprintf(latitude, sizeof(latitude), "%.7f", rmc.latitude);
        snprintf(longitude, sizeof(longitude), "%.7f", rmc.longitude);
        snprintf(speed, sizeof(speed), "%.3f", rmc.speed);
        if (isfinite(rmc.heading)) snprintf(heading, sizeof(heading), "%.3f", rmc.heading);
        if (freshGga && isfinite(gga.altitude)) snprintf(altitude, sizeof(altitude), "%.3f", gga.altitude);
    }
    if (freshGga && isfinite(gga.hdop)) snprintf(hdop, sizeof(hdop), "%.3f", gga.hdop);
    Serial.printf("GPS neo-6m %s %s %s %s %s %s %s %d %s %d\n", state, latitude, longitude,
                  altitude, speed, heading, freshRmc && *rmc.utc ? rmc.utc : "-", freshGga ? gga.satellites : -1,
                  hdop, freshGga ? gga.quality : -1);
}

void init() {
    uart_config_t config = {};
    config.baud_rate = GPS_BAUD;
    config.data_bits = UART_DATA_8_BITS;
    config.parity = UART_PARITY_DISABLE;
    config.stop_bits = UART_STOP_BITS_1;
    config.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
    config.source_clk = UART_SCLK_APB;
    if (uart_is_driver_installed(gpsPort) || uart_param_config(gpsPort, &config) != ESP_OK ||
        uart_set_pin(gpsPort, UART_PIN_NO_CHANGE, TX, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE) != ESP_OK ||
        uart_driver_install(gpsPort, 2048, 0, 0, nullptr, 0) != ESP_OK) {
        Serial.println("ERROR NEO-6M UART initialization failed");
        return;
    }
    if (xTaskCreate(receive, "paos-gps", 3072, nullptr, 1, nullptr) != pdPASS) {
        uart_driver_delete(gpsPort);
        Serial.println("ERROR NEO-6M reader task initialization failed");
    }
}

double sampledDistance = 0, previousLatitude = 0, previousLongitude = 0;
uint32_t previousPositionAt = 0;
bool motionValid = false, moving = false, movementStarted = false, movementStopped = false, distanceEvent = false;

double metresBetween(double lat1, double lon1, double lat2, double lon2) {
    constexpr double radians = 0.017453292519943295;
    const double dlat = (lat2 - lat1) * radians, dlon = (lon2 - lon1) * radians;
    const double a = sin(dlat / 2) * sin(dlat / 2) + cos(lat1 * radians) * cos(lat2 * radians) * sin(dlon / 2) * sin(dlon / 2);
    return 12742017.6 * asin(sqrt(fmin(1.0, fmax(0.0, a))));
}
void sampleMotion(float speed) {
    movementStarted = movementStopped = distanceEvent = false;
    portENTER_CRITICAL(&sampleLock);
    const Fix fix = rmcFix;
    const uint32_t stamp = rmcAt;
    portEXIT_CRITICAL(&sampleLock);
    motionValid = isfinite(speed) && fix.valid;
    if (!motionValid) { moving = false; previousPositionAt = 0; return; }
    const bool nextMoving = speed * 100 >= MOVEMENT_SPEED_CMS;
    movementStarted = nextMoving && !moving;
    movementStopped = moving && !nextMoving;
    moving = nextMoving;
    if (stamp == previousPositionAt) return;
    if (previousPositionAt && uint32_t(stamp - previousPositionAt) < fixTimeoutMs) {
        const double delta = metresBetween(previousLatitude, previousLongitude, fix.latitude, fix.longitude);
        if (delta >= DISTANCE_NOISE_CM / 100.0 && delta <= 500.0 * uint32_t(stamp - previousPositionAt) / 1000 + 10) {
            const double old = sampledDistance;
            sampledDistance = fmin(1000000.0, sampledDistance + delta);
            distanceEvent = int(old / DISTANCE_STEP_M) != int(sampledDistance / DISTANCE_STEP_M);
        }
    }
    previousLatitude = fix.latitude; previousLongitude = fix.longitude; previousPositionAt = stamp;
}
float read_moving() { return motionValid ? float(moving) : NAN; }
float read_movement_started() { return motionValid ? float(movementStarted) : NAN; }
float read_movement_stopped() { return motionValid ? float(movementStopped) : NAN; }
float read_distance() { return motionValid ? float(sampledDistance) : NAN; }
float read_distance_event() { return motionValid ? float(distanceEvent) : NAN; }

float read() {
    portENTER_CRITICAL(&sampleLock);
    if (static_cast<uint32_t>(millis() - lastRmcMs) >= fixTimeoutMs || invalidData ||
        (ggaAt && uint32_t(millis() - ggaAt) < fixTimeoutMs && !ggaFix.valid)) latestSpeed = NAN;
    const float speed = latestSpeed;
    portEXIT_CRITICAL(&sampleLock);
    sampleMotion(speed);
    return speed;
}

float metric(int field) {
    portENTER_CRITICAL(&sampleLock);
    const Fix rmc = rmcFix, gga = ggaFix;
    const uint32_t now = millis();
    const bool fresh = receivedData && uint32_t(now - dataAt) < fixTimeoutMs;
    const bool hasRmc = rmcAt && uint32_t(now - rmcAt) < fixTimeoutMs;
    const bool hasGga = ggaAt && uint32_t(now - ggaAt) < fixTimeoutMs;
    const bool invalid = invalidData;
    portEXIT_CRITICAL(&sampleLock);
    if (!fresh || invalid) return NAN;
    const bool valid = hasRmc && rmc.valid && (!hasGga || gga.valid);
    if (field == 7) return valid ? 1.0f : 0.0f;
    if (field == 4) return hasGga && gga.satellites >= 0 ? float(gga.satellites) : NAN;
    if (field == 5) return hasGga ? float(gga.hdop) : NAN;
    if (field == 6) return hasGga && gga.quality >= 0 ? float(gga.quality) : NAN;
    if (field == 8) {
        if (!hasRmc || !*rmc.utc) return NAN;
        return float((rmc.utc[0] - '0') * 36000 + (rmc.utc[1] - '0') * 3600 +
                     (rmc.utc[3] - '0') * 600 + (rmc.utc[4] - '0') * 60 +
                     (rmc.utc[6] - '0') * 10 + (rmc.utc[7] - '0'));
    }
    if (!valid) return NAN;
    switch (field) {
        case 0: return float(rmc.latitude);
        case 1: return float(rmc.longitude);
        case 2: return hasGga ? float(gga.altitude) : NAN;
        case 3: return float(rmc.heading);
        default: return NAN;
    }
}

float read_latitude() { return metric(0); }
float read_longitude() { return metric(1); }
float read_altitude() { return metric(2); }
float read_heading() { return metric(3); }
float read_satellites() { return metric(4); }
float read_hdop() { return metric(5); }
float read_quality() { return metric(6); }
float read_fix() { return metric(7); }
float read_utc() { return metric(8); }

float read_geofence() {
    if (!GEOFENCE_ENABLED) return NAN;
    portENTER_CRITICAL(&sampleLock);
    const Fix fix = rmcFix;
    const bool valid = receivedData && !invalidData && rmcAt &&
                       uint32_t(millis() - rmcAt) < fixTimeoutMs && fix.valid &&
                       (!ggaAt || uint32_t(millis() - ggaAt) >= fixTimeoutMs || ggaFix.valid);
    portEXIT_CRITICAL(&sampleLock);
    if (!valid) return NAN;
    constexpr double radians = 0.017453292519943295;
    const double latitude = fix.latitude * radians;
    constexpr double centre = GEOFENCE_LAT / 1000000.0 * radians;
    const double deltaLatitude = (fix.latitude - GEOFENCE_LAT / 1000000.0) * radians;
    const double deltaLongitude = (fix.longitude - GEOFENCE_LON / 1000000.0) * radians;
    const double a = sin(deltaLatitude / 2) * sin(deltaLatitude / 2) +
                     cos(latitude) * cos(centre) * sin(deltaLongitude / 2) * sin(deltaLongitude / 2);
    const double distance = 12742017.6 * asin(sqrt(fmin(1.0, fmax(0.0, a))));
    return distance <= GEOFENCE_RADIUS ? 1.0f : 0.0f;
}

float read_fix_acquired() {
    static bool previous = false;
    const float current = read_fix();
    const bool valid = isfinite(current) && current == 1;
    const bool acquired = valid && !previous;
    previous = valid;
    return isfinite(current) ? float(acquired) : NAN;
}

float read_fix_lost() {
    static bool previous = false;
    const float current = read_fix();
    const bool valid = isfinite(current) && current == 1;
    const bool lost = previous && !valid;
    previous = valid;
    return lost ? 1.0f : isfinite(current) ? 0.0f : NAN;
}
