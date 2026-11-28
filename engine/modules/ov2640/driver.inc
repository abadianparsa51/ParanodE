bool ready = false;
unsigned long frames = 0;
unsigned long lastFrame = 0;
camera_fb_t *outgoing = nullptr;
size_t cursor = 0;
void init() {
    camera_config_t cfg = {};
    cfg.ledc_channel = LEDC_CHANNEL_0;
    cfg.ledc_timer = LEDC_TIMER_0;
    cfg.pin_d0 = 5; cfg.pin_d1 = 18; cfg.pin_d2 = 19; cfg.pin_d3 = 21;
    cfg.pin_d4 = 36; cfg.pin_d5 = 39; cfg.pin_d6 = 34; cfg.pin_d7 = 35;
    cfg.pin_xclk = 0; cfg.pin_pclk = 22; cfg.pin_vsync = 25; cfg.pin_href = 23;
    cfg.pin_sccb_sda = 26; cfg.pin_sccb_scl = 27;
    cfg.pin_pwdn = 32; cfg.pin_reset = -1;
    cfg.xclk_freq_hz = 20000000;
    cfg.pixel_format = PIXFORMAT_JPEG;
    cfg.frame_size = FRAMESIZE_QQVGA;
    cfg.jpeg_quality = 20;
    cfg.fb_count = 1;
    cfg.fb_location = psramFound() ? CAMERA_FB_IN_PSRAM : CAMERA_FB_IN_DRAM;
    ready = esp_camera_init(&cfg) == ESP_OK;
    if (!ready) Serial.println("ERROR ov2640 camera initialization failed");
}
void drive(bool enabled, float) {
    if (!outgoing) {
        if (!enabled || !ready || millis() - lastFrame < 1600) return;
        lastFrame = millis();
        outgoing = esp_camera_fb_get();
        if (!outgoing) return;
        cursor = 0;
        Serial.println("JPEG BEGIN");
    }
    // Leave time for servo motion, sensor sampling and serial commands between chunks.
    if (Serial.availableForWrite() < 110) return;
    static const char hex[] = "0123456789abcdef";
    char chunk[97];
    size_t length = min(size_t(48), outgoing->len - cursor);
    for (size_t i = 0; i < length; ++i) {
        unsigned char byte = outgoing->buf[cursor + i];
        chunk[i*2] = hex[byte >> 4];
        chunk[i*2+1] = hex[byte & 15];
    }
    chunk[length*2] = 0;
    Serial.print("JPEG ");
    Serial.println(chunk);
    cursor += length;
    if (cursor == outgoing->len) {
        Serial.println("JPEG END");
        esp_camera_fb_return(outgoing);
        outgoing = nullptr;
        ++frames;
    }
}
float status() { return ready ? frames : NAN; }
