void rectangle(int x, int y, int w, int h, uint16_t pixel) {
    if (w <= 0 || h <= 0 || x < 0 || y < 0 || x >= width || y >= height) return;
    w = w > width - x ? width - x : w;
    h = h > height - y ? height - y : h;
    const uint8_t columns[] = {0, uint8_t(x), 0, uint8_t(x + w - 1)};
    const uint8_t rows[] = {0, uint8_t(y), 0, uint8_t(y + h - 1)};
    command(0x2a, columns, sizeof(columns));
    command(0x2b, rows, sizeof(rows));
    SPI.beginTransaction(SPISettings(8000000, MSBFIRST, SPI_MODE0));
    digitalWrite(CS, LOW);
    digitalWrite(DC, LOW);
    SPI.transfer(0x2c);
    digitalWrite(DC, HIGH);
    for (int i = 0; i < w * h; ++i) SPI.transfer16(pixel);
    digitalWrite(CS, HIGH);
    SPI.endTransaction();
}

void drawImage(const uint16_t *data, int x, int y, int w, int h, int scale) {
    const uint8_t columns[] = {0, uint8_t(x), 0, uint8_t(x + w * scale - 1)};
    const uint8_t rows[] = {0, uint8_t(y), 0, uint8_t(y + h * scale - 1)};
    command(0x2a, columns, sizeof(columns));
    command(0x2b, rows, sizeof(rows));
    SPI.beginTransaction(SPISettings(8000000, MSBFIRST, SPI_MODE0));
    digitalWrite(CS, LOW);
    digitalWrite(DC, LOW);
    SPI.transfer(0x2c);
    digitalWrite(DC, HIGH);
    for (int row = 0; row < h * scale; ++row)
        for (int column = 0; column < w * scale; ++column)
            SPI.transfer16(data[(row / scale) * w + column / scale]);
    digitalWrite(CS, HIGH);
    SPI.endTransaction();
}


#include "../../display-font.inc"
