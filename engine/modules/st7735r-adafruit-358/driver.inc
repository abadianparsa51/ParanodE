constexpr uint16_t color = ((RED & 0xf8) << 8) | ((GREEN & 0xfc) << 3) | (BLUE >> 3);
constexpr uint16_t width = 128;
constexpr uint16_t height = 160;
bool sleeping = false;
bool waking = false;
bool rendered = false;
bool available = false;
unsigned requestedAt = 0;
int brightness = 0;
int screenSelection = -1;

void drive_screen(bool enabled, float value) {
    screenSelection = enabled ? int(value) : -1;
}

float status_screen() { return screenSelection < 0 ? NAN : float(screenSelection); }

void command(uint8_t opcode, const uint8_t *data = nullptr, size_t count = 0) {
    SPI.beginTransaction(SPISettings(8000000, MSBFIRST, SPI_MODE0));
    digitalWrite(CS, LOW);
    digitalWrite(DC, LOW);
    SPI.transfer(opcode);
    digitalWrite(DC, HIGH);
    for (size_t i = 0; i < count; ++i) SPI.transfer(data[i]);
    digitalWrite(CS, HIGH);
    SPI.endTransaction();
}

void drawStatus() {
    const uint8_t columns[] = {0, 0, 0, width - 1};
    const uint8_t rows[] = {0, 0, 0, height - 1};
    command(0x2a, columns, sizeof(columns));
    command(0x2b, rows, sizeof(rows));
    SPI.beginTransaction(SPISettings(8000000, MSBFIRST, SPI_MODE0));
    digitalWrite(CS, LOW);
    digitalWrite(DC, LOW);
    SPI.transfer(0x2c);
    digitalWrite(DC, HIGH);
    for (unsigned i = 0; i < width * height; ++i) SPI.transfer16(color);
    digitalWrite(CS, HIGH);
    SPI.endTransaction();
    rendered = true;
}

#include "font.inc"

void setBrightness(int value) {
    ledcWrite(CHANNEL, (value * 255 + 50) / 100);
    brightness = value;
}

void init() {
    for (int pin : {CS, DC, RST, LITE}) {
        digitalWrite(pin, pin == CS || pin == RST ? HIGH : LOW);
        pinMode(pin, OUTPUT);
    }
    if (ledcSetup(CHANNEL, 5000, 8) == 0) {
        Serial.println("ERROR TFT PWM setup failed");
        return;
    }
    ledcAttachPin(LITE, CHANNEL);
    setBrightness(0);
    SPI.begin(CLK, -1, MOSI, CS);
    digitalWrite(RST, LOW);
    delay(20);
    digitalWrite(RST, HIGH);
    delay(120);
    command(0x11);
    delay(120);
    const uint8_t pixelFormat = 0x05;
    const uint8_t orientation = ROTATE ? 0x00 : 0xc0;
    command(0x3a, &pixelFormat, 1);
    command(0x36, &orientation, 1);
    command(0x13);
    command(0x29);
    available = true;
}

void drive(bool enabled, float value) {
    if (!available) return;
    if (!enabled) {
        if (brightness) setBrightness(0);
        if (SLEEP_ON_RELEASE && !sleeping && (!waking || millis() - requestedAt >= 120)) {
            command(0x28);
            command(0x10);
            requestedAt = millis();
            sleeping = true;
            waking = false;
        }
        return;
    }
    if (sleeping) {
        if (millis() - requestedAt < 120) return;
        command(0x11);
        requestedAt = millis();
        waking = true;
        sleeping = false;
        return;
    }
    if (waking) {
        if (millis() - requestedAt < 120) return;
        command(0x29);
        waking = false;
        rendered = false;
    }
    const int level = int(roundf(value));
    if (level && !rendered) drawStatus();
    if (level != brightness) setBrightness(level);
}

float status() { return available ? float(brightness) : NAN; }

bool blanked = false, inverted = false;
void drive_blank(bool enabled, float value) {
    const bool next = enabled && value >= 1;
    if(next != blanked && available) command(next ? 0x28 : 0x29);
    blanked = next;
}
void drive_invert(bool enabled, float value) {
    const bool next = enabled && value >= 1;
    if(next != inverted && available) command(next ? 0x21 : 0x20);
    inverted = next;
}
float status_blank(){return available ? float(blanked) : NAN;}
float status_invert(){return available ? float(inverted) : NAN;}
