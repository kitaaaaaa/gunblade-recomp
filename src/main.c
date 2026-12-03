/* Boot test: run the recompiled Gunblade NY for N frames, then report what it touched.
 * usage: gunblade_boot [romdir] [frames] */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "board/model2.h"
#include "board/m2io.h"

extern int i960_profile;
void i960_profile_dump(int top);

static uint64_t stop_frame = 120;

static void report(void)
{
    extern uint32_t uart_busy_reads, uart_bytes_sent;
    printf("frames %llu, cycles %lld, ip %08x, intena %03x\n",
           (unsigned long long)m2.frame, (long long)m2.cpu.cycles, m2.cpu.ip, m2.intena);
    printf("copro: %u words in, %u out, %u starved reads, pc %05x%s, IOP writes %u (geometrizer IOP %u, program %u)\n",
           m2.copro_in, m2.copro_out, m2.copro_starve, m2.copro->pc, m2.copro->halted ? " HALTED" : "",
           m2.copro_iop_writes, m2.geo_iop_writes, m2.geocnt);
    printf("geometrizer: %llu frames parsed; last: %d polygons, %d windows, %u commands, %u unknown raster commands\n",
           (unsigned long long)m2.geo_frames, m2.geo_frame.count, m2.geo_frame.windows, m2.geo_frame.ops, m2.geo_frame.unknown_ops);
    printf("uart: %u bytes sent, %u busy polls; link board %u reads / %u writes\n", uart_bytes_sent, uart_busy_reads, m2.comm_reads, m2.comm_writes);
    printf("render mode register: %08x\n", m2.render_mode);
    printf("unimplemented device pages touched (reads / writes):\n");
    for (int p = 0; p < 0x10000; p++)
        if (m2.stub_reads[p] || m2.stub_writes[p])
            printf("  %08x  %8u / %8u\n", (unsigned)p << 16, m2.stub_reads[p], m2.stub_writes[p]);
    if (i960_profile) { printf("most-called functions:\n"); i960_profile_dump(40); }
    if (getenv("M2_SOUND")) { extern void snd_close_wav(void); snd_close_wav(); }
    {   /* DEBUG: M2_POLYDUMP=<file>: each polygon of the last geometrizer frame at its screen position (native pixels,
           y down), projected as the renderer does (src/video/m2video.c poly_bounds): index window n th0 cx cy minx maxx miny maxy */
        const char *d = getenv("M2_POLYDUMP");
        FILE *f = d ? fopen(d, "w") : NULL;
        if (f) {
            int hs = m2.stub[0x104] ? *(int16_t *)m2.stub[0x104] : 0, vs = m2.stub[0x106] ? *(int16_t *)m2.stub[0x106] : 0;
            int crtc_x = 84 + hs, crtc_y = 130 + vs;
            for (int i = 0; i < m2.geo_frame.count; i++) {
                const M2Poly *p = &m2.geo_frame.polys[i];
                float sx = 0, sy = 0, b[4] = { 1e9f, -1e9f, 1e9f, -1e9f };
                for (int k = 0; k < p->n; k++) {
                    float z = p->z[k] > 1e-6f ? p->z[k] : 1e-6f;
                    float x = (float)(crtc_x + p->center[0]) + p->x[k] / z, y = (float)(384 - p->center[1] + crtc_y) - p->y[k] / z;
                    sx += x; sy += y;
                    if (x < b[0]) b[0] = x; if (x > b[1]) b[1] = x; if (y < b[2]) b[2] = y; if (y > b[3]) b[3] = y;
                }
                fprintf(f, "%d %d %d %04x %.2f %.2f %.2f %.2f %.2f %.2f %x %x %x %u\n", i, p->window, p->n, p->th[0], sx / p->n, sy / p->n, b[0], b[1], b[2], b[3], p->tag[0], p->tag[1], p->tag[2], p->tag[3]);
            }
            fclose(f);
        }
    }
    {   /* DEBUG: M2_DUMP=<prefix>: write tile RAM, char RAM, work RAM, palette page for offline inspection */
        const char *d = getenv("M2_DUMP");
        if (d) {
            const struct { const char *n; uint8_t *p; size_t s; } r[] = { { "tile", m2.tile_ram, 0x10000 }, { "char", m2.char_ram, 0x80000 },
                                                                        { "work", m2.workram, 0x100000 }, { "pal", m2.pal_page, 0x10000 }, { "backup", m2.backup, 0x10000 } };
            for (int i = 0; i < 5; i++) {
                char fn[512];
                snprintf(fn, sizeof fn, "%s_%s.bin", d, r[i].n);
                FILE *f = fopen(fn, "wb");
                if (f) { fwrite(r[i].p, 1, r[i].s, f); fclose(f); }
            }
        }
    }
}

static void on_frame(void)
{
    if (getenv("M2_PROGRESS") && m2.frame % 300 == 0)
        fprintf(stderr, "frame %llu: copro in %u out %u\n", (unsigned long long)m2.frame, m2.copro_in, m2.copro_out);
    {   /* test runs: inputs back to idle each frame, then M2_SCRIPT (src/script.c) */
        extern void script_inputs(void);
        m2_inputs.in0 = m2_inputs.in1 = m2_inputs.in2 = 0xff;
        script_inputs();
        extern void autoplay_inputs(void); autoplay_inputs();   /* M2_AUTOPLAY (src/autoplay.c) */
    }
    {   /* DEBUG: M2_AIMLOG=<file>: per frame, the inputs a0 a2 and the centre of the crosshair's polygons (texture
           header 0x00C0 in window 4) at their screen position, projected as the renderer does; "-" when none */
        static FILE *f; static int checked;
        if (!checked) { checked = 1; const char *d = getenv("M2_AIMLOG"); if (d) f = fopen(d, "w"); }
        if (f) {
            int hs = m2.stub[0x104] ? *(int16_t *)m2.stub[0x104] : 0, vs = m2.stub[0x106] ? *(int16_t *)m2.stub[0x106] : 0;
            float b[4] = { 1e9f, -1e9f, 1e9f, -1e9f };
            int n = 0;
            for (int i = 0; i < m2.geo_frame.count; i++) {
                const M2Poly *p = &m2.geo_frame.polys[i];
                if (p->th[0] != 0x00c0 || p->window != 4) continue;
                n++;
                for (int k = 0; k < p->n; k++) {
                    float z = p->z[k] > 1e-6f ? p->z[k] : 1e-6f;
                    float x = (float)(84 + hs + p->center[0]) + p->x[k] / z, y = (float)(384 - p->center[1] + 130 + vs) - p->y[k] / z;
                    if (x < b[0]) b[0] = x; if (x > b[1]) b[1] = x; if (y < b[2]) b[2] = y; if (y > b[3]) b[3] = y;
                }
            }
            if (n == 22) fprintf(f, "%llu %02x %02x %.2f %.2f\n", (unsigned long long)m2.frame, m2_inputs.analog[0], m2_inputs.analog[2], (b[0] + b[1]) / 2, (b[2] + b[3]) / 2);
            else fprintf(f, "%llu %02x %02x - -\n", (unsigned long long)m2.frame, m2_inputs.analog[0], m2_inputs.analog[2]);
        }
    }
    {   /* DEBUG: M2_WATCH=addr,addr,...: work RAM words (0x500000-0x5FFFFF) printed to stderr whenever one changes */
        static uint32_t wa[16], wv[16]; static int wn = -1;
        if (wn < 0) { wn = 0; const char *e = getenv("M2_WATCH"); while (e && *e && wn < 16) { char *q; wa[wn++] = (uint32_t)strtoul(e, &q, 16); e = *q ? q + 1 : q; } }
        int ch = 0;
        for (int i = 0; i < wn; i++) { uint32_t v; memcpy(&v, m2.workram + (wa[i] & 0xffffc), 4); if (v != wv[i]) { wv[i] = v; ch = 1; } }
        if (ch) { fprintf(stderr, "watch %llu:", (unsigned long long)m2.frame); for (int i = 0; i < wn; i++) fprintf(stderr, " %06x=%08x", wa[i], wv[i]); fprintf(stderr, "\n"); }
    }
    {   /* DEBUG: M2_CAMLOG=<file>: per frame, the view matrix written by m2geo_cam_writer (12 floats), "-" when none */
        static FILE *f; static int checked;
        extern uint32_t m2geo_course_cam[12]; extern int m2geo_cam_seen;
        if (!checked) { checked = 1; const char *d = getenv("M2_CAMLOG"); if (d) f = fopen(d, "w"); }
        if (f) {
            fprintf(f, "%llu", (unsigned long long)m2.frame);
            if (m2geo_cam_seen) for (int i = 0; i < 12; i++) { float v; memcpy(&v, &m2geo_course_cam[i], 4); fprintf(f, " %.6g", v); }
            else fprintf(f, " -");
            fprintf(f, "\n");
            m2geo_cam_seen = 0;
        }
    }
    if (m2.frame >= stop_frame) { report(); exit(0); }
}

int main(int argc, char **argv)
{
    const char *roms = "roms/gunblade";
    int pos = 0;
    for (int i = 1; i < argc; i++) {
        if (pos++ == 0) roms = argv[i];
        else stop_frame = strtoull(argv[i], NULL, 10);
    }
    i960_profile = getenv("I960_PROFILE") != NULL;
    m2_init(roms, getenv("M2_EEPROM"));   /* default: blank EEPROM, not saved */
    {   /* DEBUG: M2_IN3=<hex> / M2_IN0=<hex> / M2_IN1=<hex>: hold these active-low input bytes */
        const char *e;
        if ((e = getenv("M2_IN3"))) m2_inputs.in3 = (uint8_t)strtoul(e, NULL, 16);
        if ((e = getenv("M2_IN0"))) m2_inputs.in0 = (uint8_t)strtoul(e, NULL, 16);
        if ((e = getenv("M2_IN1"))) m2_inputs.in1 = (uint8_t)strtoul(e, NULL, 16);
    }
    {   /* DEBUG: M2_GEOTRACE=<parsed list number>: print that list's commands with their writers (src/video/m2geo.c) */
        extern int m2geo_trace_frame;
        const char *e = getenv("M2_GEOTRACE");
        if (e) m2geo_trace_frame = atoi(e);
    }
    if (getenv("M2_SOUND")) { extern int snd_start(const char *, int); snd_start(roms, 0); }   /* headless; M2_WAV=file.wav records */
    m2.on_frame = on_frame;
    i960_run(&m2.cpu);
    return 0;
}
