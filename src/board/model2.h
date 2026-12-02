#ifndef MODEL2_H
#define MODEL2_H
#include <stdint.h>
#include "../cpu/i960.h"
#include "../copro/sharc_rt.h"
#include "../video/m2geo.h"

/* Sega Model 2B-CRX board running Gunblade NY (MAME gunblade) */
typedef struct M2 {
    I960 cpu;
    SH *copro;                  /* copro SHARC: recompiled program (tools/sharcrecomp.py) on src/copro/sharc_rt.h */
    uint32_t *copro_data;       /* "copro_data" ROM, 0x800000 bytes: the copro's external DM 0x1C00000 */
    uint8_t *prog, *data;
    uint8_t *ram200, *workram, *bufferram, *backup;
    uint8_t *tile_ram, *char_ram, *pal_page, *xlat_page;   /* System 24 tilemap, palette, colour tables */
    uint32_t *polygon_rom;      /* "polygons" 0x1000000 bytes, 32-bit words */
    uint16_t *texture_rom;      /* "textures" 0x800000 bytes, 16-bit words */
    uint8_t *texram0, *texram1; /* 2B texture RAM: plain RAM, 1 MB each (0x11000000 / 0x11200000, mirrored) */
    uint8_t *lumaram;           /* 0x8000 bytes, one per 16-bit unit at 0x11400000 */
    uint32_t geoctl, geocnt, geo_write_start, geo_read_start;
    M2Frame geo_frame;          /* polygons built at the last geometrizer frame start */
    uint64_t geo_frames;
    uint8_t *stub[0x10000];
    uint32_t stub_reads[0x10000], stub_writes[0x10000];
    uint32_t coproctl, coprocnt, copro_in, copro_out, copro_starve, copro_iop_writes, geo_iop_writes, geo_badreg;
    uint32_t intreq, intena, videocontrol, render_mode;
    uint32_t comm_reads, comm_writes;
    uint32_t timervals[4], timerorig[4], timerrun[4];
    int64_t timerstart[4];
    double next_vblank;
    uint64_t frame;
    void (*on_frame)(void);
} M2;

extern M2 m2;
/* romdir holds the gunblade set's files. eeprom_path NULL = blank EEPROM, not saved. */
void m2_init(const char *romdir, const char *eeprom_path);

#endif
