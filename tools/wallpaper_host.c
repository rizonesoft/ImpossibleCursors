/* Host storage for the pinned OS scaler. Source channels are independent, so
 * keep stb's RGBA order throughout instead of swapping R and B twice. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#define STBI_ONLY_JPEG
#define STBI_NO_SIMD
#define STB_IMAGE_IMPLEMENTATION
#include "stb_image.h"
#define STB_TRUETYPE_IMPLEMENTATION
#include "stb_truetype.h"

typedef struct {
    uint32_t width, height, *pixels, alloc_size, from_pmm, from_surface;
} image_t;
typedef struct {
    uint32_t *pixels, width, height, stride, owner;
} gfx_surface_t;
typedef enum { IMAGE_FIT_STRETCH, IMAGE_FIT_FILL, IMAGE_FIT_FIT,
               IMAGE_FIT_CENTER, IMAGE_FIT_TILE } image_fit_t;
#define GFX_PMM 1
#define klog(...) ((void)0)

static void gfx_surface_init(gfx_surface_t *s, uint32_t *p, uint32_t w, uint32_t h, uint32_t stride) {
    *s = (gfx_surface_t){p, w, h, stride, 0};
}
static int gfx_surface_create_ex(gfx_surface_t *s, uint32_t w, uint32_t h) {
    gfx_surface_init(s, calloc(w * h, 4), w, h, w);
    return !s->pixels;
}
static int gfx_surface_view(gfx_surface_t *v, const gfx_surface_t *s, uint32_t x, uint32_t y, uint32_t w, uint32_t h) {
    if (x + w > s->width || y + h > s->height) return -1;
    gfx_surface_init(v, s->pixels + y * s->stride + x, w, h, s->stride);
    return 0;
}
static void image_free(image_t *img) { free(img->pixels); }
#include "image_scale.c"

int decode(const char *file, void *pixels) {
    int x, y, channels;
    unsigned char *rgb = stbi_load(file, &x, &y, &channels, 4);
    if (!rgb || x != 2560 || y != 1440) {
        stbi_image_free(rgb);
        return -1;
    }
    memcpy(pixels, rgb, x * y * 4);
    stbi_image_free(rgb);
    return 0;
}

int render(uint32_t *pixels, int mode, int w, int h, void *output) {
    image_t source = {.width=2560, .height=1440, .pixels=pixels}, dst;
    int result = image_scale(&dst, &source, w, h, mode);
    if (!result) {
        memcpy(output, dst.pixels, w * h * 4);
        image_free(&dst);
    }
    return result;
}

/* Reproduce gfx_text.c's ASCII atlas advances, kerning and baseline.
 * Return the coverage of the three labels in the rightmost 128 columns. */
int labels(unsigned char *data, unsigned char *mask) {
    const char *names[] = {"Computer", "Recycle Bin", "Control Panel"};
    stbtt_fontinfo font;
    unsigned char atlas[256 * 256];
    stbtt_bakedchar glyphs[95];
    if (!stbtt_InitFont(&font, data, 0) ||
        stbtt_BakeFontBitmap(data, 0, 14, atlas, 256, 256, 32, 95, glyphs) <= 0) return -1;
    int ascent, descent, gap;
    stbtt_GetFontVMetrics(&font, &ascent, &descent, &gap);
    float scale = stbtt_ScaleForPixelHeight(&font, 14);
    for (int i = 0; i < 3; i++) {
        int width = 0;
        for (int draw = 0; draw < 2; draw++) {
            int x = 0;
            for (const char *p = names[i]; *p; p++) {
                stbtt_bakedchar g = glyphs[*p - 32];
                if (draw) {
                    int left = 128 - 44 - width / 2 + x + (int)roundf(g.xoff);
                    int top = 72 + i * 84 + (int)(scale * ascent) + (int)roundf(g.yoff);
                    for (int r = 0; r < g.y1 - g.y0; r++)
                        for (int c = 0; c < g.x1 - g.x0; c++) {
                            if (top+r < 0 || top+r >= 256 || left+c < 0 || left+c >= 128) return -1;
                            unsigned char *pixel = mask + (top+r)*128 + left+c;
                            int a = atlas[(g.y0+r)*256 + g.x0+c];
                            *pixel += (255 - *pixel) * a / 255;
                        }
                }
                x += (int)(g.xadvance + 0.5f);
                if (p[1]) x += (int)(scale * stbtt_GetCodepointKernAdvance(&font, *p, p[1]));
            }
            width = x;
        }
    }
    return 0;
}
