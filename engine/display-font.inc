// PA OS compact 5x7 uppercase font. Each byte is one five-pixel row.
struct Glyph { char symbol; uint8_t rows[7]; };
constexpr Glyph glyphs[] = {
    {' ', {0,0,0,0,0,0,0}},
    {'A', {14,17,17,31,17,17,17}}, {'B', {30,17,17,30,17,17,30}},
    {'C', {14,17,16,16,16,17,14}}, {'D', {30,17,17,17,17,17,30}},
    {'E', {31,16,16,30,16,16,31}}, {'F', {31,16,16,30,16,16,16}},
    {'G', {14,17,16,23,17,17,15}}, {'H', {17,17,17,31,17,17,17}},
    {'I', {31,4,4,4,4,4,31}}, {'J', {7,2,2,2,18,18,12}},
    {'K', {17,18,20,24,20,18,17}}, {'L', {16,16,16,16,16,16,31}},
    {'M', {17,27,21,21,17,17,17}}, {'N', {17,25,21,19,17,17,17}},
    {'O', {14,17,17,17,17,17,14}}, {'P', {30,17,17,30,16,16,16}},
    {'Q', {14,17,17,17,21,18,13}}, {'R', {30,17,17,30,20,18,17}},
    {'S', {15,16,16,14,1,1,30}}, {'T', {31,4,4,4,4,4,4}},
    {'U', {17,17,17,17,17,17,14}}, {'V', {17,17,17,17,17,10,4}},
    {'W', {17,17,17,21,21,27,17}}, {'X', {17,17,10,4,10,17,17}},
    {'Y', {17,17,10,4,4,4,4}}, {'Z', {31,1,2,4,8,16,31}},
    {'0', {14,17,19,21,25,17,14}}, {'1', {4,12,4,4,4,4,14}},
    {'2', {14,17,1,2,4,8,31}}, {'3', {30,1,1,14,1,1,30}},
    {'4', {2,6,10,18,31,2,2}}, {'5', {31,16,16,30,1,1,30}},
    {'6', {14,16,16,30,17,17,14}}, {'7', {31,1,2,4,8,8,8}},
    {'8', {14,17,17,14,17,17,14}}, {'9', {14,17,17,15,1,1,14}},
    {'.', {0,0,0,0,0,6,6}}, {',', {0,0,0,0,6,6,4}},
    {':', {0,6,6,0,6,6,0}}, {'%', {25,25,2,4,8,19,19}},
    {'-', {0,0,0,31,0,0,0}}, {'+', {0,4,4,31,4,4,0}},
    {'/', {1,2,2,4,8,8,16}}, {'(', {2,4,8,8,8,4,2}},
    {')', {8,4,2,2,2,4,8}}, {'=', {0,31,0,31,0,0,0}},
    {'?', {14,17,1,2,4,0,4}},
};

void fillScreen(uint16_t pixel) { rectangle(0, 0, width, height, pixel); }

void drawBitmap(const uint8_t *data, int x, int y, int w, int h, uint16_t pixel, int scale) {
    for (int index = 0; index < w * h; ++index)
        if (data[index / 8] & (0x80 >> (index % 8)))
            rectangle(x + (index % w) * scale, y + (index / w) * scale, scale, scale, pixel);
}

void drawText(const char *text, int x, int y, uint16_t pixel, int scale, int font = 0) {
    const int advance = font == 1 ? 7 : font == 2 ? 4 : 6;
    for (const char *cursor = text; *cursor && x < width; ++cursor, x += advance * scale) {
        const Glyph *glyph = nullptr;
        for (const auto &candidate : glyphs)
            if (candidate.symbol == *cursor) { glyph = &candidate; break; }
        if (!glyph) continue;
        const int rows = font == 2 ? 5 : 7, columns = font == 2 ? 3 : 5;
        for (int row = 0; row < rows; ++row)
            for (int column = 0; column < columns; ++column) {
                const int sourceRow = font == 2 ? (row * 6 + 2) / 4 : row;
                const int sourceColumn = font == 2 ? column * 2 : column;
                if (glyph->rows[sourceRow] & (1 << (4 - sourceColumn)))
                    rectangle(x + column * scale, y + row * scale, (font == 1 ? 2 : 1) * scale, scale, pixel);
            }
    }
}

void drawLine(int x, int y, int w, int h, uint16_t pixel) {
    const int endX = x + w - 1, endY = y + h - 1;
    const int dx = endX - x, dy = endY - y;
    int error = dx - dy;
    while (true) {
        rectangle(x, y, 1, 1, pixel);
        if (x == endX && y == endY) break;
        const int twice = error * 2;
        if (twice > -dy) { error -= dy; ++x; }
        if (twice < dx) { error += dx; ++y; }
    }
}
void drawRect(int x, int y, int w, int h, uint16_t pixel, bool filled) {
    if (filled) { rectangle(x, y, w, h, pixel); return; }
    rectangle(x,y,w,1,pixel); rectangle(x,y+h-1,w,1,pixel);
    rectangle(x,y,1,h,pixel); rectangle(x+w-1,y,1,h,pixel);
}
void drawEllipse(int x, int y, int w, int h, uint16_t pixel, bool filled) {
    for (int row=0; row<h; ++row) for(int column=0; column<w; ++column) {
        const float dx = (column + 0.5f - w / 2.0f) / (w / 2.0f);
        const float dy = (row + 0.5f - h / 2.0f) / (h / 2.0f);
        const float innerX = w > 2 ? (column + 0.5f - w / 2.0f) / (w / 2.0f - 1) : 2;
        const float innerY = h > 2 ? (row + 0.5f - h / 2.0f) / (h / 2.0f - 1) : 2;
        if(dx*dx+dy*dy<=1 && (filled || innerX*innerX+innerY*innerY>=1))rectangle(x+column,y+row,1,1,pixel);
    }
}
