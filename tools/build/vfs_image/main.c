#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <inttypes.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <unistd.h>
#include "lfs2.h"

typedef struct {
    FILE *file;
    uint32_t block_size;
    uint32_t block_count;
} host_device_t;

static uint32_t g_block_size, g_block_count, g_read_size, g_prog_size;
static uint32_t g_cache_size, g_lookahead_size, g_block_cycles;
static off_t g_image_size;

static int parse_u32(const char *s, uint32_t *out) {
    char *end = NULL;
    errno = 0;
    unsigned long value = strtoul(s, &end, 10);
    if (errno || !s[0] || !end || *end || value == 0 || value > UINT32_MAX) return -1;
    *out = (uint32_t)value;
    return 0;
}

static off_t block_offset(lfs2_block_t block, lfs2_off_t off) {
    return (off_t)block * g_block_size + off;
}

static int bd_read(const struct lfs2_config *cfg, lfs2_block_t block,
    lfs2_off_t off, void *buffer, lfs2_size_t size) {
    host_device_t *dev = cfg->context;
    if (block >= g_block_count || off > g_block_size || size > g_block_size - off) return LFS2_ERR_IO;
    if (fseeko(dev->file, block_offset(block, off), SEEK_SET) != 0) return LFS2_ERR_IO;
    return fread(buffer, 1, size, dev->file) == size ? 0 : LFS2_ERR_IO;
}

static int bd_prog(const struct lfs2_config *cfg, lfs2_block_t block,
    lfs2_off_t off, const void *buffer, lfs2_size_t size) {
    host_device_t *dev = cfg->context;
    if (block >= g_block_count || off > g_block_size || size > g_block_size - off) return LFS2_ERR_IO;
    uint8_t *old_data = malloc(size ? size : 1);
    if (!old_data) return LFS2_ERR_NOMEM;
    if (fseeko(dev->file, block_offset(block, off), SEEK_SET) != 0 || fread(old_data, 1, size, dev->file) != size) {
        free(old_data); return LFS2_ERR_IO;
    }
    const uint8_t *new_data = buffer;
    for (size_t i = 0; i < size; i++) {
        if ((old_data[i] & new_data[i]) != new_data[i]) {
            fprintf(stderr, "Flash programming violation: block=%u offset=%u\n", (unsigned)block, (unsigned)off);
            free(old_data); return LFS2_ERR_IO;
        }
    }
    free(old_data);
    if (fseeko(dev->file, block_offset(block, off), SEEK_SET) != 0) return LFS2_ERR_IO;
    return fwrite(buffer, 1, size, dev->file) == size ? 0 : LFS2_ERR_IO;
}

static int bd_erase(const struct lfs2_config *cfg, lfs2_block_t block) {
    host_device_t *dev = cfg->context;
    if (block >= g_block_count) return LFS2_ERR_IO;
    uint8_t *erased = malloc(g_block_size);
    if (!erased) return LFS2_ERR_NOMEM;
    memset(erased, 0xFF, g_block_size);
    int ret = 0;
    if (fseeko(dev->file, block_offset(block, 0), SEEK_SET) != 0 ||
        fwrite(erased, 1, g_block_size, dev->file) != g_block_size) ret = LFS2_ERR_IO;
    free(erased);
    return ret;
}

static int bd_sync(const struct lfs2_config *cfg) {
    host_device_t *dev = cfg->context;
    if (fflush(dev->file) != 0) return LFS2_ERR_IO;
    return fsync(fileno(dev->file)) == 0 ? 0 : LFS2_ERR_IO;
}

static int image_init(FILE *file) {
    uint8_t *erased = malloc(g_block_size);
    if (!erased) return -1;
    memset(erased, 0xFF, g_block_size);
    int result = 0;
    for (off_t pos = 0; pos < g_image_size; pos += g_block_size) {
        if (fwrite(erased, 1, g_block_size, file) != g_block_size) { result = -1; break; }
    }
    free(erased);
    return result == 0 ? fflush(file) : result;
}

static int copy_file(lfs2_t *lfs, const char *source, const char *destination) {
    FILE *src = fopen(source, "rb");
    if (!src) { perror(source); return -1; }
    lfs2_file_t file;
    int ret = lfs2_file_open(lfs, &file, destination, LFS2_O_WRONLY | LFS2_O_CREAT | LFS2_O_TRUNC);
    if (ret < 0) { fprintf(stderr, "Cannot create %s: %d\n", destination, ret); fclose(src); return -1; }
    uint8_t buffer[1024]; size_t total = 0; int result = 0;
    while (1) {
        size_t n = fread(buffer, 1, sizeof(buffer), src);
        if (!n) { if (ferror(src)) result = -1; break; }
        size_t written = 0;
        while (written < n) {
            lfs2_ssize_t count = lfs2_file_write(lfs, &file, buffer + written, n - written);
            if (count <= 0) { fprintf(stderr, "Write error: %s (%ld)\n", destination, (long)count); result = -1; break; }
            written += (size_t)count; total += (size_t)count;
        }
        if (result) break;
    }
    if (fclose(src) != 0) result = -1;
    ret = lfs2_file_close(lfs, &file);
    if (ret < 0) { fprintf(stderr, "Close error: %s (%d)\n", destination, ret); result = -1; }
    if (!result) printf("  %-12s %zu bytes\n", destination, total);
    return result;
}

static int verify_file(lfs2_t *lfs, const char *path) {
    struct lfs2_info info;
    int ret = lfs2_stat(lfs, path, &info);
    if (ret < 0 || info.type != LFS2_TYPE_REG) { fprintf(stderr, "Missing or invalid VFS file: %s (%d)\n", path, ret); return -1; }
    return 0;
}

int main(int argc, char **argv) {
    // argc == 11: development (boot.py + main.py)
    // argc == 10: production  (boot.py only)
    if (argc != 10 && argc != 11) {
        fprintf(stderr,
            "Usage: %s output.bin boot.py [main.py] block_size block_count "
            "read_size prog_size cache_size lookahead_size block_cycles\n",
            argv[0]);
        return 1;
    }

    const int has_main = (argc == 11);
    const int geometry_arg = has_main ? 4 : 3;

    if (parse_u32(argv[geometry_arg], &g_block_size) ||
        parse_u32(argv[geometry_arg + 1], &g_block_count) ||
        parse_u32(argv[geometry_arg + 2], &g_read_size) ||
        parse_u32(argv[geometry_arg + 3], &g_prog_size) ||
        parse_u32(argv[geometry_arg + 4], &g_cache_size) ||
        parse_u32(argv[geometry_arg + 5], &g_lookahead_size) ||
        parse_u32(argv[geometry_arg + 6], &g_block_cycles)) {
        fprintf(stderr, "Invalid numeric VFS geometry argument\n"); return 1;
    }
    if (g_block_size % g_read_size || g_block_size % g_prog_size ||
        g_cache_size < g_read_size || g_cache_size < g_prog_size ||
        g_cache_size % g_read_size || g_cache_size % g_prog_size ||
        g_cache_size > g_block_size || g_lookahead_size % 8) {
        fprintf(stderr, "Invalid LittleFS geometry: check read/prog/cache/block/lookahead values\n"); return 1;
    }
    if ((uint64_t)g_block_size * g_block_count > (uint64_t)INT64_MAX) { fprintf(stderr, "VFS image is too large\n"); return 1; }
    g_image_size = (off_t)((uint64_t)g_block_size * g_block_count);
    const char *image_path = argv[1];
    const char *boot_path = argv[2];
    const char *main_path = has_main ? argv[3] : NULL;
    printf("Uvoxio VFS image generator\nImage size: %lld bytes\nBlock size: %u\nBlock count: %u\n\n", (long long)g_image_size, g_block_size, g_block_count);
    FILE *image = fopen(image_path, "w+b");
    if (!image) { perror(image_path); return 1; }
    if (image_init(image) != 0) { fprintf(stderr, "Cannot initialize image\n"); fclose(image); return 1; }
    host_device_t dev = { .file = image, .block_size = g_block_size, .block_count = g_block_count };
    struct lfs2_config cfg = {
        .context = &dev, .read = bd_read, .prog = bd_prog, .erase = bd_erase, .sync = bd_sync,
        .read_size = g_read_size, .prog_size = g_prog_size,
        .block_size = g_block_size, .block_count = g_block_count,
        .block_cycles = (int32_t)g_block_cycles, .cache_size = g_cache_size,
        .lookahead_size = g_lookahead_size,
    };
    lfs2_t lfs; memset(&lfs, 0, sizeof(lfs));
    int ret = lfs2_format(&lfs, &cfg);
    if (ret < 0) { fprintf(stderr, "LittleFS2 format failed: %d\n", ret); fclose(image); return 1; }
    ret = lfs2_mount(&lfs, &cfg);
    if (ret < 0) { fprintf(stderr, "LittleFS2 mount failed: %d\n", ret); fclose(image); return 1; }
    printf("LittleFS2 mounted. Copying files:\n");
    int result = copy_file(&lfs, boot_path, "/boot.py");
    if (!result && has_main) {
        result = copy_file(&lfs, main_path, "/main.py");
    }
    if (!result) {
        result = verify_file(&lfs, "/boot.py");
    }
    if (!result && has_main) {
        result = verify_file(&lfs, "/main.py");
    }
    ret = lfs2_unmount(&lfs);
    if (ret < 0) { fprintf(stderr, "LittleFS2 unmount failed: %d\n", ret); result = 1; }
    if (bd_sync(&cfg) != 0) { fprintf(stderr, "Image sync failed\n"); result = 1; }
    if (fclose(image) != 0) result = 1;
    if (result) { fprintf(stderr, "VFS image generation failed\n"); return 1; }
    struct stat st;
    if (stat(image_path, &st) != 0 || st.st_size != g_image_size) { fprintf(stderr, "Invalid image size\n"); return 1; }
    printf("\nVFS image created successfully: %s (%lld bytes)\n", image_path, (long long)st.st_size);
    return 0;
}
