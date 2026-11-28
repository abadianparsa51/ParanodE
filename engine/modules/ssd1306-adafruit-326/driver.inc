constexpr int width = 128, height = 64;
uint8_t framebuffer[1024] = {};
bool blanked = false, inverted = false, sleeping = true, waking = false;
int brightness = 0, screenSelection = -1;
bool available = false;
bool initialized = false;
int contrast = -1;

bool commands(const uint8_t *values, size_t count) {
    Wire.beginTransmission(0x3d);
    Wire.write(0x00);
    Wire.write(values, count);
    return Wire.endTransmission() == 0;
}
bool configure() {
    const uint8_t setup[] = {0xae, 0xd5, 0x80, 0xa8, 0x3f, 0xd3, 0, 0x40,
        0x8d, 0x14, 0x20, 0, 0xa1, 0xc8, 0xda, 0x12, 0x81, 0,
        0xd9, 0xf1, 0xdb, 0x40, 0xa4, 0xa6, 0x2e};
    if (!commands(setup, sizeof(setup))) return false;
    const uint8_t area[] = {0x21, 0, 127, 0x22, 0, 7};
    if (!commands(area, sizeof(area))) return false;
    for (int offset = 0; offset < 1024; offset += 16) {
        Wire.beginTransmission(0x3d);
        Wire.write(0x40);
        for (int i = 0; i < 16; ++i) {
            const int column = (offset + i) % 128, page = (offset + i) / 128;
            Wire.write(uint8_t(column == 0 || column == 127 ? 255 : page == 0 ? 1 : page == 7 ? 128 : 0));
        }
        if (Wire.endTransmission()) return false;
    }
    contrast = -1; inverted = false;
    return true;
}
void init() {
    Wire.begin(SDA_PIN, SCL_PIN, 100000);
    initialized = configure();
    available = initialized;
}
void drive(bool enabled, float value) {
    if (!initialized) { initialized = configure(); available = initialized; }
    if (!initialized) return;
    const int requested = enabled ? int(value) : 0;
    brightness = requested; sleeping = requested == 0;
    if (requested == contrast) return;
    const uint8_t data[] = {0x81, uint8_t((requested * 255 + 50) / 100), uint8_t(requested && !blanked ? 0xaf : 0xae)};
    available = commands(data, sizeof(data));
    initialized = available;
    if (available) contrast = requested;
}
float status() { return available ? float(contrast < 0 ? 0 : contrast) : NAN; }

#include "font.inc"
void flush() {
    const uint8_t area[] = {0x21,0,127,0x22,0,7};
    if(!commands(area,sizeof(area))){available=initialized=false;return;}
    for(int offset=0;offset<1024;offset+=16){
        Wire.beginTransmission(0x3d);Wire.write(0x40);Wire.write(framebuffer+offset,16);
        if(Wire.endTransmission()){available=initialized=false;return;}
    }
}
void drive_screen(bool enabled,float value){screenSelection=enabled ? int(value) : -1;}
float status_screen(){return screenSelection<0 ? NAN : float(screenSelection);}
void drive_blank(bool enabled,float value){
    const bool next=enabled && value>=1;
    if(next!=blanked && available){const uint8_t c[]={uint8_t(next || sleeping ? 0xae : 0xaf)};available=commands(c,1);initialized=available;}
    blanked=next;
}
void drive_invert(bool enabled,float value){
    const bool next=enabled && value>=1;
    if(next!=inverted && available){const uint8_t c[]={uint8_t(next ? 0xa7 : 0xa6)};available=commands(c,1);initialized=available;}
    inverted=next;
}
float status_blank(){return available ? float(blanked) : NAN;}
float status_invert(){return available ? float(inverted) : NAN;}
