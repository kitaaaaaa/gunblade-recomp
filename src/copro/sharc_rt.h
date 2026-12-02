/* ADSP-2106x runtime for SHARC programs recompiled by tools/sharcrecomp.py.
 *
 * The semantics are those of tools/sharcsim.py (the reference interpreter, from the ADSP-2106x User's
 * Manual rev 2.1): 40-bit register file (32-bit value << 8 | 8 extra bits), MODE1 TRUNC=1 / RND32=1 float
 * rules (IEEE single, round toward zero, denormals flushed, NaN -> all ones), Table 3.2 conditions, the
 * interpreter's sequencer model (loop end tested after the last instruction, delay slots always run).
 * Only the operations a program uses are generated; tools/sharcrecomp.py refuses anything else.
 */
#pragma once
#include <stdint.h>
#include <string.h>
#include <fenv.h>
#include <math.h>
#include "sharc_seed_tables.h"

#pragma STDC FENV_ACCESS ON

typedef struct SH {
    uint64_t R[16];                     /* 40-bit register file */
    uint32_t I[16], M[16], L[16], B[16];
    uint32_t mode1, mode2, astat;
    int az, an, av, ac, af, ai, sz, sv, ss, btf, mn;
    uint32_t pcstk[32]; int pcsp;       /* PC stack: returns and loop tops */
    struct { uint32_t top, end, cnt; int term; } loop[8]; int lsp;
    uint32_t pend_t, pend_ret; int pend_left, pend_kind;   /* delayed branch in flight */
    uint32_t pc;                        /* resume / dispatch address */
    int halted;                         /* FLAG2 error set or fatal */
    uint32_t dm[0x20000];               /* internal memory 0x20000-0x3FFFF (normal words) */
    uint32_t iop[0x100];                /* addresses below 0x100 (IOP registers): stored only */
    const uint32_t *ext; uint32_t ext_words;   /* external DM 0x1C00000.. */
    uint32_t *buf;                      /* external DM 0x1400000-0x1BFFFFF: the board's buffer RAM, word & 0x7FFF (MAME copro_sharc_buffer) */
    uint32_t in[1024]; uint32_t in_rd, in_wr;  /* input FIFO (DM 0x400000-0xBFFFFF) */
    uint32_t out[1024]; uint32_t out_rd, out_wr; /* output FIFO (DM 0xC00000-0x13FFFFF) */
} SH;

enum { PK_JUMP, PK_JUMPLA, PK_CALL, PK_RTS };

static inline uint32_t RF(SH *c, int i) { return (uint32_t)(c->R[i] >> 8); }
static inline void RW(SH *c, int i, uint32_t v) { c->R[i] = (uint64_t)v << 8; }

/* ---------------- memory ---------------- */
static inline void sh_fatal(SH *c, const char *what, uint32_t a);
static inline uint32_t sh_rd(SH *c, uint32_t a)
{
    if (a >= 0x20000 && a < 0x40000) return c->dm[a - 0x20000];
    if (a >= 0x400000 && a < 0xC00000) {
        if (c->in_rd == c->in_wr) { sh_fatal(c, "FIFO read while empty", a); return 0; }
        return c->in[c->in_rd++ & 1023];
    }
    if (a >= 0x1C00000 && a < 0x1E00000) { uint32_t o = a - 0x1C00000; return (c->ext && o < c->ext_words) ? c->ext[o] : 0; }
    if (a >= 0x1400000 && a < 0x1C00000 && c->buf) return c->buf[a & 0x7FFF];
    if (a < 0x100) return c->iop[a];
    sh_fatal(c, "read from unmapped DM", a);
    return 0;
}
static inline void sh_wr(SH *c, uint32_t a, uint32_t v)
{
    if (a >= 0x20000 && a < 0x40000) { c->dm[a - 0x20000] = v; return; }
    if (a >= 0xC00000 && a < 0x1400000) { c->out[c->out_wr++ & 1023] = v; return; }
    if (a >= 0x1400000 && a < 0x1C00000 && c->buf) { c->buf[a & 0x7FFF] = v; return; }
    if (a < 0x100) { c->iop[a] = v; return; }
    sh_fatal(c, "write to unmapped DM", a);
}

/* ---------------- floats (32-bit patterns) ---------------- */
#define SH_ONES 0xFFFFFFFFu
#define SH_NORM_MAX 0x7F7FFFFFu
static inline int sh_isnan(uint32_t a) { return (a & 0x7F800000u) == 0x7F800000u && (a & 0x7FFFFFu); }
static inline int sh_isinf(uint32_t a) { return (a & 0x7FFFFFFFu) == 0x7F800000u; }
static inline uint32_t sh_in(uint32_t a) { return (a & 0x7F800000u) ? a : (a & 0x80000000u); }
static inline uint32_t sh_out(uint32_t r) { if (sh_isnan(r)) return SH_ONES; if (!(r & 0x7F800000u)) return r & 0x80000000u; return r; }
static inline float sh_tof(uint32_t a) { float f; memcpy(&f, &a, 4); return f; }
static inline uint32_t sh_tou(float f) { uint32_t a; memcpy(&a, &f, 4); return a; }

static inline void setf_float(SH *c, uint32_t r, int ai)
{
    c->az = (r & 0x7FFFFFFFu) == 0; c->an = r >> 31; c->av = (r & 0x7FFFFFFFu) == SH_NORM_MAX; c->ac = 0; c->af = 1; c->ai = ai;
}
static inline void setf_fix(SH *c, uint32_t r, int av, int ac)
{
    c->az = r == 0; c->an = r >> 31; c->av = av; c->ac = ac; c->af = 0; c->ai = 0;
}

/* FE_TOWARDZERO is set by the generated entry point for the whole run */
static inline uint32_t f_add(uint32_t a, uint32_t b)
{
    a = sh_in(a); b = sh_in(b);
    if (sh_isnan(a) || sh_isnan(b)) return SH_ONES;
    volatile float x = sh_tof(a), y = sh_tof(b);
    return sh_out(sh_tou(x + y));
}
static inline uint32_t f_sub(uint32_t a, uint32_t b) { return f_add(a, b ^ 0x80000000u); }
static inline uint32_t f_mul_nf(uint32_t a, uint32_t b)
{
    a = sh_in(a); b = sh_in(b);
    if (sh_isnan(a) || sh_isnan(b)) return SH_ONES;
    volatile float x = sh_tof(a), y = sh_tof(b);
    return sh_out(sh_tou(x * y));
}

/* float multiply: MN = sign of the result (Appendix B p555: "set if the result is negative"; whether -0
   counts is not stated - the sign bit is used, as in tools/sharcsim.py); the other multiplier flags are not
   modelled (no condition on them is generated) */
static inline uint32_t f_mul(SH *c, uint32_t a, uint32_t b) { uint32_t r = f_mul_nf(a, b); c->mn = r >> 31; return r; }

/* ALU operations: return the 32-bit result and set the ALU flags as tools/sharcsim.py does */
static inline uint32_t alu_fadd(SH *c, uint32_t a, uint32_t b) { uint32_t r = f_add(a, b); setf_float(c, r, 0); return r; }
static inline uint32_t alu_fsub(SH *c, uint32_t a, uint32_t b) { uint32_t r = f_sub(a, b); setf_float(c, r, 0); return r; }
static inline uint32_t alu_fneg(SH *c, uint32_t a) { a = sh_in(a); uint32_t r = sh_isnan(a) ? SH_ONES : a ^ 0x80000000u; setf_float(c, r, 0); return r; }
static inline uint32_t alu_fabs(SH *c, uint32_t a) { a = sh_in(a); uint32_t r = sh_isnan(a) ? SH_ONES : a & 0x7FFFFFFFu; setf_float(c, r, 0); return r; }
static inline uint32_t alu_fpass(SH *c, uint32_t a) { a = sh_in(a); uint32_t r = sh_isnan(a) ? SH_ONES : a; setf_float(c, r, 0); return r; }
static inline uint32_t alu_fcopysign(SH *c, uint32_t a, uint32_t b)
{
    a = sh_in(a); b = sh_in(b);
    uint32_t r = (sh_isnan(a) || sh_isnan(b)) ? SH_ONES : (a & 0x7FFFFFFFu) | (b & 0x80000000u);
    setf_float(c, r, 0); return r;
}
static inline uint32_t alu_recips(SH *c, uint32_t a)
{
    a = sh_in(a); uint32_t r;
    if (sh_isnan(a)) r = SH_ONES;
    else if (!(a & 0x7FFFFFFFu)) r = (a & 0x80000000u) | 0x7F800000u;
    else {
        int e = (int)((a >> 23) & 0xFF) - 127;
        r = e > 125 ? (a & 0x80000000u) : (a & 0x80000000u) | ((uint32_t)(-e - 1 + 127) << 23) | sharc_recips_seed[(a & 0x7FFFFFu) >> 16];
    }
    setf_float(c, r, 0); return r;
}
static inline uint32_t alu_rsqrts(SH *c, uint32_t a)
{
    a = sh_in(a); uint32_t r;
    if (sh_isnan(a) || a > 0x80000000u) r = SH_ONES;
    else if (!(a & 0x7FFFFFFFu)) r = (a & 0x80000000u) | 0x7F800000u;
    else if (a == 0x7F800000u) r = 0;
    else {
        int e = (int)((a >> 23) & 0xFF) - 127;
        int fe = e >= 0 ? e / 2 : -((-e + 1) / 2);
        r = ((uint32_t)(-fe - 1 + 127) << 23) | sharc_rsqrts_seed[(a & 0xFFFFFFu) >> 17];
    }
    setf_float(c, r, 0); return r;
}
static inline uint32_t alu_logb(SH *c, uint32_t a)   /* ALUSAT off */
{
    a = sh_in(a); uint32_t r;
    if (sh_isnan(a)) r = SH_ONES;
    else if (sh_isinf(a)) r = 0x7F800000u;
    else if (!(a & 0x7FFFFFFFu)) r = 0xFF800000u;
    else r = (uint32_t)((int)((a >> 23) & 0xFF) - 127);
    setf_fix(c, r, 0, 0); return r;
}
static inline uint32_t alu_fix(SH *c, uint32_t a)    /* TRUNC=1: toward -infinity; ALUSAT off */
{
    a = sh_in(a); uint32_t r;
    if (sh_isnan(a) || sh_isinf(a)) r = SH_ONES;
    else {
        double d = floor((double)sh_tof(a));
        r = (d >= 2147483648.0 || d < -2147483648.0) ? SH_ONES : (uint32_t)(int32_t)d;
    }
    setf_fix(c, r, 0, 0); return r;
}
/* FLOAT: 40-bit result (31-bit mantissa), toward zero; returned as the 40-bit register value */
static inline uint64_t alu_float(SH *c, uint32_t x)
{
    int32_t s = (int32_t)x;
    c->az = s == 0; c->an = s < 0; c->av = 0; c->ac = 0; c->af = 1; c->ai = 0;
    if (!s) return 0;
    uint64_t sg = s < 0, m = s < 0 ? (uint64_t)(-(int64_t)s) : (uint64_t)s;
    int e = 63 - __builtin_clzll(m);
    m = e > 31 ? m >> (e - 31) : m << (31 - e);
    return (sg << 39) | ((uint64_t)(e + 127) << 31) | (m & 0x7FFFFFFFu);
}
static inline uint32_t alu_add(SH *c, uint32_t a, uint32_t b, int sub, int one)
{
    int64_t sa = (int32_t)a, sb = one ? 1 : (int32_t)b;
    uint64_t ub = one ? 1u : b;
    int64_t s = sub ? sa - sb : sa + sb;
    uint64_t u = sub ? (uint64_t)a + ((~(uint32_t)ub) & 0xFFFFFFFFu) + 1 : (uint64_t)a + ub;
    uint32_t r = (uint32_t)s;
    setf_fix(c, r, !(s >= -2147483648LL && s < 2147483648LL), (int)((u >> 32) & 1));
    return r;
}
static inline uint32_t alu_neg(SH *c, uint32_t a)
{
    int64_t s = -(int64_t)(int32_t)a;
    uint64_t u = (uint64_t)((~a) & 0xFFFFFFFFu) + 1;
    uint32_t r = (uint32_t)s;
    setf_fix(c, r, !(s >= -2147483648LL && s < 2147483648LL), (int)((u >> 32) & 1));
    return r;
}
static inline uint32_t alu_logic(SH *c, uint32_t r) { setf_fix(c, r, 0, 0); return r; }
static inline void alu_comp(SH *c, uint32_t a, uint32_t b)
{
    int32_t x = (int32_t)a, y = (int32_t)b;
    c->az = x == y; c->an = x < y; c->av = 0; c->ac = 0; c->af = 0; c->ai = 0;
}
static inline void alu_fcomp(SH *c, uint32_t a, uint32_t b)
{
    a = sh_in(a); b = sh_in(b);
    if (sh_isnan(a) || sh_isnan(b)) { c->az = 0; c->an = 0; c->av = 0; c->ac = 0; c->af = 1; c->ai = 1; return; }
    float x = sh_tof(a), y = sh_tof(b);
    c->az = x == y; c->an = x < y; c->av = 0; c->ac = 0; c->af = 1; c->ai = 0;
}
/* shifter */
static inline uint32_t sh_shift(SH *c, int arith, uint32_t a, int32_t amt)
{
    uint32_t r;
    if (amt >= 32) r = 0;
    else if (amt <= -32) r = arith ? ((a >> 31) ? 0xFFFFFFFFu : 0) : 0;
    else if (amt >= 0) r = a << amt;
    else r = arith ? (uint32_t)((int32_t)a >> -amt) : a >> -amt;
    c->sz = r == 0; c->sv = amt > 0 && a != 0; c->ss = 0;
    return r;
}
static inline void sh_btst(SH *c, uint32_t a, int32_t amt)
{
    if (amt >= 0 && amt <= 31) { c->sz = !((a >> amt) & 1); c->sv = 0; }
    else { c->sz = 1; c->sv = 1; }
    c->ss = 0;
}

/* ---------------- conditions (Table 3.2) ---------------- */
static inline int sh_cond(SH *c, int k, int term)
{
    int sat = (c->mode1 >> 13) & 1;
    int lt = (!c->af && (c->an ^ (c->av && !sat))) || (c->af && c->an && !c->az);
    int le = (!c->af && (c->an ^ (c->av && !sat))) || (c->af && c->an) || c->az;
    int v;
    if (k == 31) return !term;
    switch (k & 15) {
    case 0: v = c->az; break;
    case 1: v = lt; break;
    case 2: v = le; break;
    case 3: v = c->ac; break;
    case 4: v = c->av; break;
    case 6: v = c->mn; break;
    case 7: v = c->sv; break;
    case 8: v = c->sz; break;
    case 9: v = c->in_rd == c->in_wr; break;   /* FLAG0_IN: input FIFO empty */
    case 10: v = 0; break;                      /* FLAG1_IN: output FIFO never full */
    case 13: v = c->btf; break;
    case 15: { int r = c->lsp && c->loop[c->lsp - 1].cnt == 1; return (k == 15 && !term) ? !r : r; }
    default: sh_fatal(c, "condition not modelled", (uint32_t)k); return 0;
    }
    return k < 16 ? v : !v;
}

/* ---------------- universal registers ---------------- */
static inline uint64_t sh_ureg_rd(SH *c, int u)   /* R: 40-bit; others: 32-bit value */
{
    if (u < 0x10) return c->R[u];
    switch (u >> 4) {
    case 1: return c->I[u & 15];
    case 2: return c->M[u & 15];
    case 3: return c->L[u & 15];
    case 4: return c->B[u & 15];
    }
    if (u == 0x7C) return c->astat;
    if (u == 0x7B) return c->mode1;
    sh_fatal(c, "ureg read not modelled", (uint32_t)u);
    return 0;
}
static inline uint32_t sh_ureg_mem(SH *c, int u) { uint64_t v = sh_ureg_rd(c, u); return u < 0x10 ? (uint32_t)(v >> 8) : (uint32_t)v; }
static inline void sh_ureg_wr(SH *c, int u, uint64_t v, int from40)
{
    if (u < 0x10) { c->R[u] = from40 ? v : (uint64_t)(uint32_t)v << 8; return; }
    uint32_t v32 = from40 ? (uint32_t)(v >> 8) : (uint32_t)v;
    switch (u >> 4) {
    case 1: c->I[u & 15] = v32; return;
    case 2: c->M[u & 15] = v32; return;
    case 3: c->L[u & 15] = v32; if (v32) sh_fatal(c, "circular buffer not modelled", v32); return;
    case 4: c->B[u & 15] = v32; c->I[u & 15] = v32; return;
    }
    if (u == 0x7B) { c->mode1 = v32; if (v32 != 0x18000u) sh_fatal(c, "MODE1 other than 0x18000 not modelled", v32); return; }
    if (u == 0x7A) { c->mode2 = v32; return; }
    sh_fatal(c, "ureg write not modelled", (uint32_t)u);
}

/* ---------------- sequencer ---------------- */
/* address after a (no branch): the loop end test, as tools/sharcsim.py next_seq */
static inline uint32_t sh_next_seq(SH *c, uint32_t a)
{
    while (c->lsp && c->loop[c->lsp - 1].end == a) {
        int i = c->lsp - 1;
        if (c->loop[i].term < 0) {
            if (c->loop[i].cnt == 1) { c->lsp--; c->pcsp--; continue; }
            c->loop[i].cnt--;
            return c->loop[i].top;
        }
        if (sh_cond(c, c->loop[i].term, 1)) { c->lsp--; c->pcsp--; continue; }
        return c->loop[i].top;
    }
    return a + 1;
}
static inline void sh_do(SH *c, uint32_t a, uint32_t end, int term, uint32_t cnt)
{
    if (c->pcsp >= 32 || c->lsp >= 8) { sh_fatal(c, "stack overflow", a); return; }
    c->pcstk[c->pcsp++] = a + 1;
    c->loop[c->lsp].top = a + 1; c->loop[c->lsp].end = end; c->loop[c->lsp].term = term; c->loop[c->lsp].cnt = cnt;
    c->lsp++;
}

/* host side */
#include <stdio.h>
static inline void sh_fatal(SH *c, const char *what, uint32_t a)
{
    if (!c->halted) fprintf(stderr, "sharc: %s (%08x) at pc %05x\n", what, a, c->pc);
    c->halted = 2;
}
static inline void sh_push(SH *c, uint32_t w) { c->in[c->in_wr++ & 1023] = w; }
static inline int sh_avail(const SH *c) { return (int)(c->out_wr - c->out_rd); }
static inline uint32_t sh_pop(SH *c) { return sh_avail(c) ? c->out[c->out_rd++ & 1023] : 0; }
