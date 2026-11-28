void rectangle(int x, int y, int w, int h, uint16_t pixel) {
    if(w <= 0 || h <= 0 || x < 0 || y < 0 || x >= width || y >= height)return;
    w = w > width-x ? width-x : w; h = h > height-y ? height-y : h;
    const bool lit = ((pixel >> 11) * 255 / 31 * 2126 + ((pixel >> 5) & 63) * 255 / 63 * 7152 + (pixel & 31) * 255 / 31 * 722) >= 1280000;
    for(int row=y; row<y+h; ++row)for(int col=x; col<x+w; ++col){
        uint8_t &value = framebuffer[(row/8)*128+col];
        if(lit)value |= uint8_t(1 << (row%8)); else value &= uint8_t(~(1 << (row%8)));
    }
}

void drawImage(const uint16_t *data, int x, int y, int w, int h, int scale) {
    for(int row=0; row<h; ++row)for(int col=0; col<w; ++col)
        rectangle(x+col*scale,y+row*scale,scale,scale,data[row*w+col]);
}


#include "../../display-font.inc"
