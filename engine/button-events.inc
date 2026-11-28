esp_timer_handle_t buttonTimer = nullptr;
portMUX_TYPE buttonLock = portMUX_INITIALIZER_UNLOCKED;
bool pressed = false;
bool toggled = false;
bool candidate = false;
bool available = false;
int64_t candidateChangedUs = 0;
int64_t pressedAtUs = 0, releasedAtUs = 0;
bool longReported = false;
uint8_t clicks = 0, reportedClicks = 0, pendingEvents = 0;

void sampleButton(void *) {
    const bool observed = digitalRead(SENSE) == (ACTIVE_HIGH ? HIGH : LOW);
    const int64_t now = esp_timer_get_time();
    if (observed != candidate) {
        candidate = observed;
        candidateChangedUs = now;
    } else if (now - candidateChangedUs >= int64_t(DEBOUNCE_MS) * 1000) {
        portENTER_CRITICAL(&buttonLock);
        if (pressed != candidate) {
            pressed = candidate;
            if (pressed) {
                toggled = !toggled;
                pressedAtUs = now;
                longReported = false;
                pendingEvents |= 1;
            } else {
                pendingEvents |= 2;
                if (!longReported) {
                    if (clicks < 10) ++clicks;
                    releasedAtUs = now;
                }
            }
        }
        if (pressed && !longReported && now - pressedAtUs >= int64_t(LONG_PRESS_MS) * 1000) {
            pendingEvents |= 4;
            longReported = true;
            clicks = 0;
        }
        if (clicks && !pressed && now - releasedAtUs >= int64_t(CLICK_WINDOW_MS) * 1000) {
            reportedClicks = clicks;
            if (clicks == 1) pendingEvents |= 8;
            if (clicks == 2) pendingEvents |= 16;
            if (clicks == 3) pendingEvents |= 32;
            clicks = 0;
        }
        portEXIT_CRITICAL(&buttonLock);
    }
}

void init() {
    pinMode(SENSE, INPUT);
    candidateChangedUs = esp_timer_get_time();
    esp_timer_create_args_t timerArgs = {};
    timerArgs.callback = sampleButton;
    timerArgs.name = "paos-button";
    available = esp_timer_create(&timerArgs, &buttonTimer) == ESP_OK &&
                esp_timer_start_periodic(buttonTimer, 5000) == ESP_OK;
    if (!available) Serial.println("ERROR button sampling unavailable");
}

float read() {
    if (!available) return NAN;
    portENTER_CRITICAL(&buttonLock);
    const bool state = pressed;
    portEXIT_CRITICAL(&buttonLock);
    return state ? 1.0f : 0.0f;
}

float event(uint8_t mask) {
    if (!available) return NAN;
    portENTER_CRITICAL(&buttonLock);
    const bool occurred = pendingEvents & mask;
    pendingEvents &= ~mask;
    portEXIT_CRITICAL(&buttonLock);
    return occurred ? 1.0f : 0.0f;
}
float read_press() { return event(1); }
float read_release() { return event(2); }
float read_long_press() { return event(4); }
float read_short_press() { return event(8); }
float read_double_press() { return event(16); }
float read_click_count() {
    if (!available) return NAN;
    portENTER_CRITICAL(&buttonLock);
    const uint8_t count = reportedClicks;
    reportedClicks = 0;
    portEXIT_CRITICAL(&buttonLock);
    return float(count);
}

float read_triple_press() { return event(32); }
float read_toggled() {
    if(!available)return NAN;
    portENTER_CRITICAL(&buttonLock);const bool value=toggled;portEXIT_CRITICAL(&buttonLock);
    return value ? 1.0f : 0.0f;
}
float read_held_ms() {
    if(!available)return NAN;
    portENTER_CRITICAL(&buttonLock);
    const int64_t duration = pressed ? (esp_timer_get_time()-pressedAtUs)/1000 : 0;
    portEXIT_CRITICAL(&buttonLock);
    return duration>1000000 ? 1000000.0f : float(duration);
}
