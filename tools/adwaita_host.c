/* Run the unmodified pinned cursor driver with host storage and a 48 px framebuffer. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define VFS_O_READ 0
#define klog(...) ((void)0)
struct vfs_node { FILE *file; long size; };
static struct vfs_node *vfs_open(const char *path, int mode) {
    static struct vfs_node node;
    const char prefix[] = "C:\\Impossible\\System\\Cursors\\";
    if (strncmp(path, prefix, sizeof(prefix)-1)) return NULL;
    node.file = fopen(path + sizeof(prefix)-1, "rb");
    if (!node.file) return NULL;
    fseek(node.file, 0, SEEK_END);
    node.size = ftell(node.file);
    return &node;
}
static int vfs_read(struct vfs_node *node, uint32_t pos, uint32_t n, void *buf) {
    if (n > 524288 || fseek(node->file, pos, SEEK_SET)) return -1;
    return fread(buf, 1, n, node->file);
}
static void vfs_close(struct vfs_node *node) { fclose(node->file); }
static void *pmm_alloc_run(unsigned pages) { return calloc(pages, 4096); }
static void pmm_free_run(void *buf, unsigned pages) { free(buf); }
typedef struct { uint32_t *pixels; } gfx_surface_t;
static int gfx_surface_create_ex(gfx_surface_t *s, unsigned w, unsigned h) {
    s->pixels = calloc(w*h, 4);
    return !s->pixels;
}
static void gfx_surface_destroy_ex(gfx_surface_t *s) { free(s->pixels); s->pixels = NULL; }
static uint32_t screen[48][48];
static unsigned fb_get_width(void) { return 48; }
static unsigned fb_get_height(void) { return 48; }
static uint32_t fb_read_pixel(unsigned x, unsigned y) { return screen[y][x]; }
static void fb_put_pixel(unsigned x, unsigned y, uint32_t color) { screen[y][x] = color; }

#include "cursor.c"

int main(void) {
    cursor_init();
    for (int i = 0; i < CURSOR_COUNT; i++) {
        cursor_set_shape(i);
        const cursor_image_t *im = get_active_image();
        if (!im || im->width > 48 || im->height > 48) return 1;
        uint32_t state[] = {im->width, im->height, im->hotspot_x, im->hotspot_y,
                            im->pixels == fallback_pixels_all[i]};
        fwrite(state, sizeof(state), 1, stdout);
        fwrite(im->pixels, 4, im->width * im->height, stdout);
        const int grounds[] = {243, 32};
        for (int g = 0; g < 2; g++) {
            memset(screen, grounds[g], sizeof(screen));
            cursor_draw(im->hotspot_x, im->hotspot_y);
            for (unsigned y = 0; y < im->height; y++)
                fwrite(screen[y], 4, im->width, stdout);
            cursor_restore();
        }
    }
    return ferror(stdout) != 0;
}
