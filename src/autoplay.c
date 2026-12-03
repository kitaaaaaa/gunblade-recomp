/* Autoplay (test aid, M2_AUTOPLAY=<first frame>): each frame, point P1's gun at an enemy and keep pulling the trigger.
 * Measured at frames 3200/4200/7600 (docs/tps-mod-notes.md, "Autoplay"): the HUD objects are written from return address
 * 0x6ADD0 (their window number changes per area: 4 in area 1, 3 in area 2); the gun reticle is the polygons of
 * models 0x80CB22 and 0x80CCAC; the game marks enemies with rings drawn by other HUD models (24 ring
 * polygons first, then pointer triangles). The target is the ring centre nearest the reticle. The reticle is stepped
 * toward it with the measured gun slopes (X about 3.3..4.0 px per count, Y about 2.86 px per count).
 * Before the first frame the gun is held at 0,0 as in the headless runs, so the windowed and headless runs match.
 * M2_AUTOLOG=<file>: per frame, reticle, target and gun values. Call once per frame after the other inputs are set. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "board/model2.h"
#include "board/m2io.h"

static int proj(const M2Poly *p, float *cx, float *cy)
{
    int hs = m2.stub[0x104] ? *(int16_t *)m2.stub[0x104] : 0, vs = m2.stub[0x106] ? *(int16_t *)m2.stub[0x106] : 0;
    float sx = 0, sy = 0;
    if (!p->n) return 0;
    for (int k = 0; k < p->n; k++) {
        float z = p->z[k] > 1e-6f ? p->z[k] : 1e-6f;
        sx += (float)(84 + hs + p->center[0]) + p->x[k] / z;
        sy += (float)(384 - p->center[1] + 130 + vs) - p->y[k] / z;
    }
    *cx = sx / p->n; *cy = sy / p->n;
    return 1;
}

void autoplay_inputs(void)
{
    static int on = -1;
    static unsigned long long start;
    static int ax = 0xb2, ay = 0x60;   /* current gun values */
    static FILE *log;
    if (on < 0) {
        const char *e = getenv("M2_AUTOPLAY");
        on = e && *e;
        start = on ? strtoull(e, NULL, 0) : 0;
        const char *l = getenv("M2_AUTOLOG");
        if (l) log = fopen(l, "w");
    }
    if (!on) return;
    if (m2.frame < start) {   /* M2_AUTOPRE=xx,yy (hex): gun held there instead, e.g. on a mission select box */
        static int px = -1, py;
        if (px < 0) { const char *e2 = getenv("M2_AUTOPRE"); px = py = 0; if (e2) sscanf(e2, "%x,%x", (unsigned *)&px, (unsigned *)&py); }
        m2_inputs.analog[0] = (uint8_t)px; m2_inputs.analog[2] = (uint8_t)py;
        return;
    }
    /* reticle centre: bounding box of its polygons */
    float b[4] = { 1e9f, -1e9f, 1e9f, -1e9f };
    int n = 0;
    for (int i = 0; i < m2.geo_frame.count; i++) {
        const M2Poly *p = &m2.geo_frame.polys[i];
        float x, y;
        if (p->tag[0] != 0x6add0 || (p->tag[2] != 0x80cb22 && p->tag[2] != 0x80ccac) || !proj(p, &x, &y)) continue;
        n++;
        if (x < b[0]) b[0] = x; if (x > b[1]) b[1] = x; if (y < b[2]) b[2] = y; if (y > b[3]) b[3] = y;
    }
    float chx = n ? (b[0] + b[1]) / 2 : -1, chy = n ? (b[2] + b[3]) / 2 : -1;
    /* Targets, in priority order (each the instance nearest the reticle, except the last):
       1. M2_AUTOMISSILE=1: enemy missiles, objects written from return address 0x28D94 (chain 0x28D94 / 0x6C024;
          measured: the green red-nosed missiles of the area 1 helicopter and area 3 mech, rockets in area 2); the
          largest one on screen;
       2. enemy rings (HUD objects other than the reticle, 24 ring polygons first; centre of those 24);
       3. M2_AUTOBIG=1, when neither is on screen: the largest on-screen object part (one op 0x01 command) that is not
          scenery (second writer 0x6C000), HUD (0x6ADD0), the 3D reticle (0x6C018), effects (0x6C03C), shadows (0x9F2E8),
          missile exhaust (0x28D90) or the small unidentified 0x6C030 / 0x6C05C objects. Measured need: the area 2 ICBM
          truck (writer 0x318F4) and the area 3 mech's entrance (writer 0x28C80) carry no ring. */
    static int use_missile = -1, use_big;
    if (use_missile < 0) { const char *e2 = getenv("M2_AUTOMISSILE"); use_missile = e2 && *e2 == '1'; e2 = getenv("M2_AUTOBIG"); use_big = e2 && *e2 == '1'; }
    float best = 1e18f, tx = 0, ty = 0, bigarea = 0;
    int rings = 0, missiles = 0, mode = 0;   /* mode: 0 none, 'M' missile, 'R' ring, 'B' big part */
    float bx = 0, by = 0;
    for (int pass = 0; pass < 3 && !mode; pass++) {
        if ((pass == 0 && !use_missile) || (pass == 2 && !use_big)) continue;
        for (int i = 0; i < m2.geo_frame.count;) {
            const M2Poly *p = &m2.geo_frame.polys[i];
            int j = i + 1;
            while (j < m2.geo_frame.count && m2.geo_frame.polys[j].tag[3] == p->tag[3] && m2.geo_frame.polys[j].window == p->window) j++;
            int take = 0, last = j;
            if (!p->tag[3]) take = 0;
            else if (pass == 0) take = p->tag[0] == 0x28d94;
            else if (pass == 1) { take = p->tag[0] == 0x6add0 && p->tag[2] != 0x80cb22 && p->tag[2] != 0x80ccac && j - i >= 24; last = i + 24; }
            else take = p->tag[1] != 0x6c000 && p->tag[0] != 0x6add0 && p->tag[0] != 0x6c018 && p->tag[0] != 0x6c03c && p->tag[0] != 0x9f2e8
                        && p->tag[0] != 0x28d90 && p->tag[0] != 0x6c030 && p->tag[0] != 0x6c05c;
            if (take) {
                float r[4] = { 1e9f, -1e9f, 1e9f, -1e9f };
                for (int k = i; k < last; k++) {
                    const M2Poly *q = &m2.geo_frame.polys[k];
                    if (pass == 1) {   /* rings: polygon centres, as measured */
                        float x, y;
                        if (!proj(q, &x, &y)) continue;
                        if (x < r[0]) r[0] = x; if (x > r[1]) r[1] = x; if (y < r[2]) r[2] = y; if (y > r[3]) r[3] = y;
                    } else {
                        int hs = m2.stub[0x104] ? *(int16_t *)m2.stub[0x104] : 0, vs = m2.stub[0x106] ? *(int16_t *)m2.stub[0x106] : 0;
                        for (int v = 0; v < q->n; v++) {
                            float z = q->z[v] > 1e-6f ? q->z[v] : 1e-6f;
                            float x = (float)(84 + hs + q->center[0]) + q->x[v] / z, y = (float)(384 - q->center[1] + 130 + vs) - q->y[v] / z;
                            if (x < r[0]) r[0] = x; if (x > r[1]) r[1] = x; if (y < r[2]) r[2] = y; if (y > r[3]) r[3] = y;
                        }
                    }
                }
                /* rings: centre of the full box, kept when on screen (as before); others: centre of the on-screen part */
                float c0 = r[0] < 0 ? 0 : r[0], c1 = r[1] > 496 ? 496 : r[1], c2 = r[2] < 0 ? 0 : r[2], c3 = r[3] > 384 ? 384 : r[3];
                if (pass == 1) { float x = (r[0] + r[1]) / 2, y = (r[2] + r[3]) / 2; c0 = c1 = x; c2 = c3 = y;
                                 if (!(x >= 0 && x <= 496 && y >= 0 && y <= 384)) c1 = c0 - 1; }
                if (pass == 1 ? c0 <= c1 : (c0 < c1 && c2 < c3)) {
                    float x = (c0 + c1) / 2, y = (c2 + c3) / 2;
                    if (pass == 2) {
                        float a = (c1 - c0) * (c3 - c2);
                        if (a < 496.0f * 384.0f * 0.5f && a > bigarea) { bigarea = a; bx = x; by = y; }   /* not a part filling the screen */
                    } else if (pass == 0) {   /* missiles: the largest on screen (closest); nearest-to-reticle chased small parts at the launcher */
                        float a = (c1 - c0) * (c3 - c2);
                        missiles++;
                        if (-a < best) { best = -a; tx = x; ty = y; }
                    } else {
                        rings++;
                        float d = n ? (x - chx) * (x - chx) + (y - chy) * (y - chy) : 0;
                        if (d < best) { best = d; tx = x; ty = y; }
                    }
                }
            }
            i = j;
        }
        if (pass == 0 && missiles) mode = 'M';
        if (pass == 1 && rings) mode = 'R';
        if (pass == 2 && bigarea > 0) { mode = 'B'; tx = bx; ty = by; }
    }
    if (n && mode) {
        int dx = (int)((tx - chx) / 3.6f + ((tx > chx) ? 0.5f : -0.5f)), dy = (int)((ty - chy) / 2.86f + ((ty > chy) ? 0.5f : -0.5f));
        ax += dx; ay += dy;
        if (ax < 0x7b) ax = 0x7b; if (ax > 0xea) ax = 0xea;
        if (ay < 0x26) ay = 0x26; if (ay > 0x9a) ay = 0x9a;
    }
    m2_inputs.analog[0] = (uint8_t)ax;
    m2_inputs.analog[2] = (uint8_t)ay;
    /* trigger: P1 IN1 bit 0, active low; held (M2_AUTOHOLD=1) or pulsed 4 frames on, 4 off */
    static int hold = -1;
    if (hold < 0) { const char *h = getenv("M2_AUTOHOLD"); hold = h && *h == '1'; }
    if (hold || ((m2.frame >> 2) & 1)) m2_inputs.in1 &= (uint8_t)~1;
    /* M2_AUTOCOIN=<period>: every period frames a coin (IN0 bit 0) and 30 frames later P1 start (IN0 bit 4), so the
       CONTINUE screen is answered; the countdown lasts longer than 300 frames */
    static long long coin = -1;
    if (coin < 0) { const char *c = getenv("M2_AUTOCOIN"); coin = c ? strtoll(c, NULL, 0) : 0; }
    if (coin > 0) {
        long long t = (long long)((m2.frame - start) % (unsigned long long)coin);
        if (t < 6) m2_inputs.in0 &= (uint8_t)~0x01;
        else if (t >= 30 && t < 36) m2_inputs.in0 &= (uint8_t)~0x10;
    }
    if (log) { fprintf(log, "%llu ch %.1f %.1f rings %d tgt %.1f %.1f gun %02x %02x mode %c missiles %d\n", (unsigned long long)m2.frame, chx, chy,
                       rings, tx, ty, ax, ay, mode ? mode : '-', missiles); fflush(log); }
}
