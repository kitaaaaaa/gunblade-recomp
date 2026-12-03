"""Static recompiler: a host-booted ADSP-2106x program -> C (runtime: src/copro/sharc_rt.h).

usage: python tools/sharcrecomp.py <image> <base_hex> <count_hex> <table_dm_hex>:<entries> <out.c> [--name NAME]
    image/base/count: where the i960 uploads the SHARC program from (3 halfwords per word, LS first);
    table: the program's command handler table (DM address and entry count), used as extra entry points.
Generates   void NAME(SH *c)   which runs the program from c->pc until it waits on an empty input FIFO
(c->pc is then the instruction to resume at) or stops (c->halted). Start with c->pc = 0x20005 (the reset
routine after the host-boot RTI) and c->mode1 = 0.

Every instruction is translated with the semantics of tools/sharcsim.py (the reference interpreter, from the
ADSP-2106x manual), and the output is checked against it (tools/sharcsim.py --compare-recomp). Forms that the
runtime does not model stop the generator with an error instead of being guessed.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sharcdis import load, dis, bits, sext  # noqa: E402
from sharccrawl import crawl, table_entries  # noqa: E402


class Unsupported(Exception):
    pass


MODELLED_COND = {0, 1, 2, 3, 4, 6, 7, 8, 9, 10, 13, 15, 16, 17, 18, 19, 20, 22, 23, 24, 25, 26, 29, 31}


def cond(k, term=False):
    if k not in MODELLED_COND:
        raise Unsupported('condition %d' % k)
    if k == 31 and not term:
        return '1'
    return 'sh_cond(c, %d, %d)' % (k, 1 if term else 0)


def uses_flag0(w):
    top, op, c = bits(w, 47, 45), bits(w, 44, 40), bits(w, 37, 33)
    return top == 0 and op in (6, 7, 14) and c in (9, 25)


class Gen:
    def __init__(self, pm, reach):
        self.pm, self.reach = pm, reach
        self.loopends = set()
        for a in reach:
            w = pm[a]
            if bits(w, 47, 45) == 0 and bits(w, 44, 40) in (12, 13, 14):
                self.loopends.add((a + sext(bits(w, 23, 0), 24)) & 0xFFFFFF)
        self.n = 0

    def t(self):
        self.n += 1
        return 't%d' % self.n

    # ---- compute field -> (statements computing temporaries, commits)
    def compute(self, cf, pre, commits):
        if cf == 0:
            return
        if not (cf >> 22) & 1:
            cu, op, n, x, y = bits(cf, 21, 20), bits(cf, 19, 12), bits(cf, 11, 8), bits(cf, 7, 4), bits(cf, 3, 0)
            if cu == 0:
                return self.alu(op, n, x, y, pre, commits)
            if cu == 1:
                if op == 0x30:
                    r = self.t()
                    pre.append('uint32_t %s = f_mul(c, RF(c, %d), RF(c, %d));' % (r, x, y))
                    commits.append('RW(c, %d, %s);' % (n, r))
                    return
                raise Unsupported('multiplier op %02X' % op)
            if cu == 2:
                return self.shift(op, n, x, 'RF(c, %d)' % y, pre, commits)
            raise Unsupported('compute unit 3')
        op = bits(cf, 21, 16)
        m, a = bits(cf, 15, 12), bits(cf, 11, 8)
        xm, ym, xa, ya = bits(cf, 7, 6), 4 + bits(cf, 5, 4), 8 + bits(cf, 3, 2), 12 + bits(cf, 1, 0)
        if op in (0x18, 0x19, 0x1D):
            p, s = self.t(), self.t()
            pre.append('uint32_t %s = f_mul(c, RF(c, %d), RF(c, %d));' % (p, xm, ym))
            if op == 0x1D:
                pre.append('uint32_t %s = alu_fabs(c, RF(c, %d));' % (s, xa))
            else:
                pre.append('uint32_t %s = alu_f%s(c, RF(c, %d), RF(c, %d));' % (s, 'sub' if op == 0x19 else 'add', xa, ya))
            commits.append('RW(c, %d, %s);' % (m, p))
            commits.append('RW(c, %d, %s);' % (a, s))
            return
        raise Unsupported('multifunction op %02X' % op)

    def alu(self, op, n, x, y, pre, commits):
        r = self.t()
        X, Y = 'RF(c, %d)' % x, 'RF(c, %d)' % y
        simple = {0x81: 'alu_fadd(c, %s, %s)' % (X, Y), 0x82: 'alu_fsub(c, %s, %s)' % (X, Y),
                  0xA2: 'alu_fneg(c, %s)' % X, 0xB0: 'alu_fabs(c, %s)' % X, 0xA1: 'alu_fpass(c, %s)' % X,
                  0xE0: 'alu_fcopysign(c, %s, %s)' % (X, Y), 0xC4: 'alu_recips(c, %s)' % X,
                  0xC5: 'alu_rsqrts(c, %s)' % X, 0xC1: 'alu_logb(c, %s)' % X, 0xC9: 'alu_fix(c, %s)' % X,
                  0x01: 'alu_add(c, %s, %s, 0, 0)' % (X, Y), 0x02: 'alu_add(c, %s, %s, 1, 0)' % (X, Y),
                  0x29: 'alu_add(c, %s, 0, 0, 1)' % X, 0x2A: 'alu_add(c, %s, 0, 1, 1)' % X,
                  0x22: 'alu_neg(c, %s)' % X,
                  0x40: 'alu_logic(c, %s & %s)' % (X, Y), 0x41: 'alu_logic(c, %s | %s)' % (X, Y),
                  0x42: 'alu_logic(c, %s ^ %s)' % (X, Y), 0x21: 'alu_logic(c, %s)' % X}
        if op in simple:
            pre.append('uint32_t %s = %s;' % (r, simple[op]))
            commits.append('RW(c, %d, %s);' % (n, r))
            return
        if op == 0x0A:
            pre.append('alu_comp(c, %s, %s);' % (X, Y))
            return
        if op == 0x8A:
            pre.append('alu_fcomp(c, %s, %s);' % (X, Y))
            return
        if op == 0xCA:
            pre.append('uint64_t %s = alu_float(c, %s);' % (r, X))
            commits.append('c->R[%d] = %s;' % (n, r))
            return
        raise Unsupported('ALU op %02X' % op)

    def shift(self, op, n, x, amt, pre, commits):
        if op in (0x00, 0x04):
            r = self.t()
            pre.append('uint32_t %s = sh_shift(c, %d, RF(c, %d), (int32_t)(%s));' % (r, op == 4, x, amt))
            commits.append('RW(c, %d, %s);' % (n, r))
            return
        if op == 0xCC:
            pre.append('sh_btst(c, RF(c, %d), (int32_t)(%s));' % (x, amt))
            return
        raise Unsupported('shifter op %02X' % op)

    def shiftimm(self, w, pre, commits):
        sop, data, n, x = bits(w, 21, 16) << 2, bits(w, 15, 8), bits(w, 7, 4), bits(w, 3, 0)
        amt = sext(data, 8) if sop in (0, 4) else data
        self.shift(sop, n, x, str(amt), pre, commits)

    def ureg_write(self, u, expr, from40, commits):
        if u < 0x10:
            commits.append('c->R[%d] = %s;' % (u, expr if from40 else '(uint64_t)(uint32_t)(%s) << 8' % expr))
        else:
            commits.append('sh_ureg_wr(c, 0x%X, %s, %d);' % (u, expr, from40))

    # ---- one instruction -> C lines
    def insn(self, a):
        w = self.pm[a]
        top, op = bits(w, 47, 45), bits(w, 44, 40)
        pre, commits, body = [], [], []
        br = None        # (target expr, delayed, kind, known target or None, condition expr)
        cnd = '1'
        if top == 2:                                    # type 3
            u, i, m, k, g, d, ur = bits(w, 44, 44), bits(w, 43, 41), bits(w, 40, 38), bits(w, 37, 33), bits(w, 32, 32), bits(w, 31, 31), bits(w, 30, 23)
            if g: raise Unsupported('PM data access')
            cnd = cond(k)
            self.compute(bits(w, 22, 0), pre, commits)
            ad = 'c->I[%d]' % i if u else '(c->I[%d] + c->M[%d])' % (i, m)
            if d:
                pre.append('sh_wr(c, %s, sh_ureg_mem(c, 0x%X));' % (ad, ur))
            else:
                v = self.t(); pre.append('uint32_t %s = sh_rd(c, %s);' % (v, ad))
                self.ureg_write(ur, v, 0, commits)
            if u: commits.insert(0, 'c->I[%d] += c->M[%d];' % (i, m))
        elif top == 3 and not bits(w, 44, 44):           # type 4
            i, g, d, u, k, data, dr = bits(w, 43, 41), bits(w, 40, 40), bits(w, 39, 39), bits(w, 38, 38), bits(w, 37, 33), sext(bits(w, 32, 27), 6), bits(w, 26, 23)
            if g: raise Unsupported('PM data access')
            cnd = cond(k)
            self.compute(bits(w, 22, 0), pre, commits)
            ad = 'c->I[%d]' % i if u else '(c->I[%d] + (uint32_t)%d)' % (i, data)
            if d:
                pre.append('sh_wr(c, %s, RF(c, %d));' % (ad, dr))
            else:
                v = self.t(); pre.append('uint32_t %s = sh_rd(c, %s);' % (v, ad)); commits.append('RW(c, %d, %s);' % (dr, v))
            if u: commits.insert(0, 'c->I[%d] += (uint32_t)%d;' % (i, data))
        elif top == 3:                                  # type 5
            src, k, dst = bits(w, 43, 36), bits(w, 35, 31), bits(w, 30, 23)
            cnd = cond(k)
            v = self.t(); pre.append('uint64_t %s = sh_ureg_rd(c, 0x%X);' % (v, src))
            self.compute(bits(w, 22, 0), pre, commits)
            self.ureg_write(dst, v, 1 if src < 0x10 else 0, commits)
        elif top == 4 and bits(w, 44, 44):               # type 16
            i, m, g = bits(w, 43, 41), bits(w, 40, 38), bits(w, 37, 37)
            if g: raise Unsupported('PM data access')
            pre.append('sh_wr(c, c->I[%d], 0x%Xu);' % (i, bits(w, 31, 0)))
            commits.append('c->I[%d] += c->M[%d];' % (i, m))
        elif top == 4:                                  # type 6 with data access
            i, m, k, g, d, dr = bits(w, 43, 41), bits(w, 40, 38), bits(w, 37, 33), bits(w, 32, 32), bits(w, 31, 31), bits(w, 26, 23)
            if g: raise Unsupported('PM data access')
            cnd = cond(k)
            self.shiftimm(w, pre, commits)
            if d:
                pre.append('sh_wr(c, c->I[%d], RF(c, %d));' % (i, dr))
            else:
                v = self.t(); pre.append('uint32_t %s = sh_rd(c, c->I[%d]);' % (v, i)); commits.append('RW(c, %d, %s);' % (dr, v))
            commits.insert(0, 'c->I[%d] += c->M[%d];' % (i, m))
        elif top == 5:                                  # type 15
            g, i, d, ur, data = bits(w, 44, 44), bits(w, 43, 41), bits(w, 40, 40), bits(w, 39, 32), bits(w, 31, 0)
            if g: raise Unsupported('PM data access')
            ad = '(c->I[%d] + 0x%Xu)' % (i, data)
            if d:
                pre.append('sh_wr(c, %s, sh_ureg_mem(c, 0x%X));' % (ad, ur))
            else:
                v = self.t(); pre.append('uint32_t %s = sh_rd(c, %s);' % (v, ad)); self.ureg_write(ur, v, 0, commits)
        elif top == 1 or top in (6, 7):
            raise Unsupported('instruction type %s' % ('1' if top == 1 else '10'))
        else:                                           # top == 0
            k = bits(w, 37, 33)
            if op == 0:
                pass
            elif op == 1:
                cnd = cond(k)
                self.compute(bits(w, 22, 0), pre, commits)
            elif op == 2:
                cnd = cond(k)
                self.shiftimm(w, pre, commits)
            elif op == 4:   # type 7: IF cond compute, MODIFY (I, M): I += M (manual A-26)
                g, i, m = bits(w, 38, 38), bits(w, 32, 30), bits(w, 29, 27)
                cnd = cond(k)
                self.compute(bits(w, 22, 0), pre, commits)
                commits.append('c->I[%d] += c->M[%d];' % (i + 8 * g, m + 8 * g))
            elif op in (6, 7):
                b, la, j = bits(w, 39, 39), bits(w, 38, 38), bits(w, 26, 26)
                if bits(w, 24, 24): raise Unsupported('CI')
                t = bits(w, 23, 0) if op == 6 else (a + sext(bits(w, 23, 0), 24)) & 0xFFFFFF
                br = ('0x%Xu' % t, j, 'PK_CALL' if b else ('PK_JUMPLA' if la else 'PK_JUMP'), t, cond(k))
            elif op in (8, 9):
                b, la, j, e = bits(w, 39, 39), bits(w, 38, 38), bits(w, 26, 26), bits(w, 25, 25)
                if bits(w, 24, 24): raise Unsupported('CI')
                if op == 8:
                    t, known = '((c->I[%d] + c->M[%d]) & 0xFFFFFFu)' % (8 + bits(w, 32, 30), 8 + bits(w, 29, 27)), None
                else:
                    known = (a + sext(bits(w, 32, 27), 6)) & 0xFFFFFF
                    t = '0x%Xu' % known
                cf = bits(w, 22, 0)
                if cf:   # the compute runs when (condition != ELSE), alongside the branch
                    pc2, cm2 = [], []
                    self.compute(cf, pc2, cm2)
                    body.append('if (bc != %d) { %s }' % (e, ' '.join(pc2 + cm2)))
                kind = 'PK_CALL' if b else ('PK_JUMPLA' if la else 'PK_JUMP')
                br = (t, j, kind, known, cond(k))
            elif op == 10:
                j, e = bits(w, 26, 26), bits(w, 25, 25)
                cf = bits(w, 22, 0)
                if bits(w, 24, 24): raise Unsupported('RTS (LR)')
                if cf:   # the compute runs when (condition != ELSE), alongside the return
                    pc2, cm2 = [], []
                    self.compute(cf, pc2, cm2)
                    body.append('if (bc != %d) { %s }' % (e, ' '.join(pc2 + cm2)))
                br = ('0', j, 'PK_RTS', None, cond(k))
            elif op == 11:   # only in the interrupt vectors, which this program never takes
                body.append('sh_fatal(c, "RTI (interrupts are not modelled)", 0x%Xu);' % a)
            elif op in (12, 13):
                end = (a + sext(bits(w, 23, 0), 24)) & 0xFFFFFF
                cnt = '0x%Xu' % bits(w, 39, 24) if op == 12 else '(uint32_t)sh_ureg_mem(c, 0x%X)' % bits(w, 39, 32)
                body.append('sh_do(c, 0x%Xu, 0x%Xu, -1, %s);' % (a, end, cnt))
            elif op == 14:
                end = (a + sext(bits(w, 23, 0), 24)) & 0xFFFFFF
                if k not in MODELLED_COND: raise Unsupported('termination %d' % k)
                body.append('sh_do(c, 0x%Xu, 0x%Xu, %d, 0);' % (a, end, k))
            elif op == 15:
                ur = bits(w, 39, 32)
                self.ureg_write(ur, '0x%Xu' % bits(w, 31, 0), 0, commits)
            elif op >> 2 == 4:                          # type 14
                g, d, ur, ad = bits(w, 41, 41), bits(w, 40, 40), bits(w, 39, 32), bits(w, 31, 0)
                if g: raise Unsupported('PM data access')
                if d:
                    pre.append('sh_wr(c, 0x%Xu, sh_ureg_mem(c, 0x%X));' % (ad, ur))
                else:
                    v = self.t(); pre.append('uint32_t %s = sh_rd(c, 0x%Xu);' % (v, ad)); self.ureg_write(ur, v, 0, commits)
            elif op == 20:
                bop, sreg, data = bits(w, 39, 37), 0x70 | bits(w, 35, 32), bits(w, 31, 0)
                if sreg != 0x7C: raise Unsupported('BIT on sreg %02X' % sreg)
                if bop == 0: body.append('c->astat |= 0x%Xu; if (c->astat & 0x200000u) { c->halted = 1; c->pc = 0x%Xu; return; }' % (data, a))
                elif bop == 1: body.append('c->astat &= ~0x%Xu;' % data)
                elif bop == 4: body.append('c->btf = (c->astat & 0x%Xu) == 0x%Xu;' % (data, data))
                else: raise Unsupported('BIT op %d' % bop)
            elif op == 22:                              # type 19 MODIFY
                if bits(w, 39, 39): raise Unsupported('BITREV')
                g, i = bits(w, 38, 38), bits(w, 34, 32)
                r = i + 8 * g
                body.append('c->I[%d] += 0x%Xu;' % (r, bits(w, 31, 0) if not g else bits(w, 31, 0) & 0xFFFFFF))
            else:
                raise Unsupported('opcode %d' % op)
        return pre, commits, body, br, cnd

    def emit(self, name):
        out = ['/* Generated by tools/sharcrecomp.py. Do not edit. */', '#include "sharc_rt.h"', '',
               'void %s(SH *c)' % name, '{', '    int old_round = fegetround();', '    fesetround(FE_TOWARDZERO);',
               '    goto dispatch;']
        for a in sorted(self.reach):
            w = self.pm[a]
            pre, commits, body, br, cnd = self.insn(a)
            o = ['L_%x: /* %s */ {' % (a, dis(w, a).replace('*/', '* /'))]
            if uses_flag0(w):
                o.append('    if (c->in_rd == c->in_wr) { c->pc = 0x%Xu; goto out; }' % a)
            if br:
                o.append('    int bc = %s;   /* conditions are evaluated at the start of the instruction */' % br[4])
            if cnd != '1' and (pre or commits):
                o.append('    if (%s) {' % cnd)
                o += ['        ' + l for l in pre + commits]
                o.append('    }')
            else:
                o += ['    ' + l for l in pre + commits]
            o += ['    ' + l for l in body]
            o.append('    if (c->halted) { c->pc = 0x%Xu; goto out; }' % a)
            # sequencing (as tools/sharcsim.py step)
            o.append('    if (c->pend_left) {')
            o.append('        if (--c->pend_left == 0) { c->pc = 0x%Xu; goto do_pending; }' % (a + 1))
            o.append('        %s' % self.goto(a + 1))
            o.append('    }')
            if br:
                t, j, kind, known, bc = br
                o.append('    if (bc) {')
                if j:
                    o.append('        c->pend_t = %s; c->pend_kind = %s; c->pend_left = 2; c->pend_ret = 0x%Xu;' % (t, kind, a + 3))
                    o.append('        %s' % self.goto(a + 1))
                else:
                    o.append('        uint32_t ret = %s;' % ('sh_next_seq(c, 0x%Xu)' % a if a in self.loopends else '0x%Xu' % (a + 1)))
                    if kind == 'PK_CALL':
                        o.append('        if (c->pcsp >= 32) { sh_fatal(c, "PC stack overflow", 0x%Xu); c->pc = 0x%Xu; goto out; }' % (a, a))
                        o.append('        c->pcstk[c->pcsp++] = ret | 0x80000000u;')
                    elif kind == 'PK_RTS':
                        o.append('        (void)ret; c->pc = c->pcstk[--c->pcsp]; if (!(c->pc & 0x80000000u)) { sh_fatal(c, "RTS popped a loop entry", c->pc); goto out; }')
                        o.append('        c->pc &= 0xFFFFFFu; goto dispatch;')
                    elif kind == 'PK_JUMPLA':
                        o.append('        (void)ret; c->lsp--; c->pcsp--;')
                    else:
                        o.append('        (void)ret;')
                    if kind != 'PK_RTS':
                        o.append('        %s' % (self.goto(known) if known is not None else 'c->pc = %s; goto dispatch;' % t))
                o.append('    }')
            if a in self.loopends:
                o.append('    { uint32_t nx = sh_next_seq(c, 0x%Xu); if (nx != 0x%Xu) { c->pc = nx; goto dispatch; } }' % (a, a + 1))
            o.append('    %s' % self.goto(a + 1))
            o.append('}')
            out += o
        out += ['do_pending:',
                '    switch (c->pend_kind) {',
                '    case PK_CALL: if (c->pcsp >= 32) { sh_fatal(c, "PC stack overflow", c->pc); goto out; } c->pcstk[c->pcsp++] = c->pend_ret | 0x80000000u; c->pc = c->pend_t; break;',
                '    case PK_RTS: c->pc = c->pcstk[--c->pcsp]; if (!(c->pc & 0x80000000u)) { sh_fatal(c, "RTS popped a loop entry", c->pc); goto out; } c->pc &= 0xFFFFFFu; break;',
                '    case PK_JUMPLA: c->lsp--; c->pcsp--; c->pc = c->pend_t; break;',
                '    default: c->pc = c->pend_t; break;',
                '    }',
                'dispatch:',
                '    switch (c->pc) {']
        for a in sorted(self.reach):
            out.append('    case 0x%Xu: goto L_%x;' % (a, a))
        out += ['    default: sh_fatal(c, "no code at", c->pc); goto out;', '    }',
                'out:', '    fesetround(old_round);', '}', '']
        return '\n'.join(out)

    def goto(self, a):
        return 'goto L_%x;' % a if a in self.reach else 'c->pc = 0x%Xu; goto dispatch;' % a


def main():
    a = sys.argv[1:]
    name = 'sharc_run'
    if '--name' in a:
        i = a.index('--name'); name = a[i + 1]; del a[i:i + 2]
    img = open(a[0], 'rb').read()
    pm = load(img, int(a[1], 16), int(a[2], 16))
    tdm, tn = a[3].split(':')
    seeds = [0x20005] + table_entries(pm, int(tdm, 16), int(tn, 0))
    reach = crawl(pm, seeds)
    g = Gen(pm, reach)
    try:
        src = g.emit(name)
    except Unsupported as e:
        raise SystemExit('sharcrecomp: unsupported: %s' % e)
    open(a[4], 'w', newline='\n').write(src)
    print('%s: %d instructions, %d loop ends -> %s' % (name, len(reach), len(g.loopends), a[4]))


if __name__ == '__main__':
    main()
