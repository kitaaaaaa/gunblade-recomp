"""Reference ADSP-2106x interpreter for checking the copro HLE (src/copro/copro_hle.c).

Runs the copro program itself, from 0x20005 (after the host-boot RTI), with the instruction
semantics taken from the ADSP-2106x User's Manual (docs/sharc-encoding-A.md / -B.md, chapter 2
float rules, Table 3.2 conditions). Float arithmetic is exact (fractions) and then rounded as the
manual says, so it does not share the C code's rounding method. Only the instruction forms the
copro uses are implemented; anything else raises.

usage:
  python tools/sharcsim.py --compare work/coprotest.exe [--n N] [--seed S] [--cmd HEX ...]
      random command streams through both; reports the first difference per command.
Library: Sim(pm).push(word) -> list of output words.

Model choices the manual leaves open (kept identical in the C HLE):
- exact-zero float sum/difference = +0;
- a CALL at a loop's last instruction returns to the instruction that would run next (the loop top
  while the loop continues);
- the loop end test is made after the last instruction (the copro's loops do not depend on values
  computed in their last two instructions).
"""
import os
import random
import struct
import subprocess
import sys
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sharcdis import load, bits, sext  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def seeds():
    import re
    s = open(os.path.join(ROOT, 'src', 'copro', 'sharc_seed_tables.h')).read()
    out = []
    for name in ('sharc_recips_seed', 'sharc_rsqrts_seed'):
        body = s.split(name + '[128] = {')[1].split('};')[0]
        out.append([int(x, 16) for x in re.findall(r'0x[0-9a-fA-F]+', body)])
    return out


RECIPS, RSQRTS = seeds()
ONES32 = 0xFFFFFFFF
NORM_MAX = 0x7F7FFFFF


class Stop(Exception):
    pass


# ---------------------------------------------------------------- float helpers (32-bit patterns)
def is_nan(a):
    return (a & 0x7F800000) == 0x7F800000 and (a & 0x7FFFFF) != 0


def is_inf(a):
    return (a & 0x7FFFFFFF) == 0x7F800000


def flush(a):
    return a if a & 0x7F800000 else a & 0x80000000


def val(a):
    """finite non-NaN 32-bit pattern -> Fraction (denormals already flushed)."""
    s = -1 if a >> 31 else 1
    e = (a >> 23) & 0xFF
    if e == 0:
        return Fraction(0)
    m = (a & 0x7FFFFF) | 0x800000
    return s * Fraction(m) * Fraction(2) ** (e - 150)


def rz32(v, zero_sign=0):
    """exact Fraction -> 32-bit pattern, rounded toward zero, denormal -> 0, overflow -> NORM.MAX."""
    if v == 0:
        return zero_sign << 31
    s = 1 if v < 0 else 0
    v = abs(v)
    e = v.numerator.bit_length() - v.denominator.bit_length()
    if Fraction(2) ** e > v:
        e -= 1
    while Fraction(2) ** (e + 1) <= v:
        e += 1
    if e > 127:
        return (s << 31) | NORM_MAX
    if e < -126:
        return s << 31
    m = int(v / Fraction(2) ** (e - 23))  # floor = toward zero for positive
    return (s << 31) | ((e + 127) << 23) | (m & 0x7FFFFF)


def f_add(a, b, sub=False):
    a, b = flush(a), flush(b)
    if sub:
        b ^= 0x80000000
    if is_nan(a) or is_nan(b):
        return ONES32
    if is_inf(a) or is_inf(b):
        if is_inf(a) and is_inf(b) and (a ^ b) >> 31:
            return ONES32
        return a if is_inf(a) else b
    v = val(a) + val(b)
    if v == 0 and val(a) == 0 and val(b) == 0:
        return rz32(v, (a >> 31) & (b >> 31))  # -0 + -0 = -0
    return rz32(v, 0)


def f_mul(a, b):
    a, b = flush(a), flush(b)
    if is_nan(a) or is_nan(b):
        return ONES32
    s = (a ^ b) >> 31
    if is_inf(a) or is_inf(b):
        if (a & 0x7FFFFFFF) == 0 or (b & 0x7FFFFFFF) == 0:
            return ONES32
        return (s << 31) | 0x7F800000
    return rz32(val(a) * val(b), s)


# ---------------------------------------------------------------- simulator
class Sim:
    def __init__(self, pm, ext=None, limit=200000):
        self.pm = pm
        self.ext = ext if ext is not None else {}
        self.limit = limit
        self.R = [0] * 16          # 40-bit
        self.I = [0] * 16
        self.M = [0] * 16
        self.L = [0] * 16
        self.B = [0] * 16
        self.dm = {}
        self.fifo = []
        self.out = []
        self.astat = 0
        self.f = dict(AZ=0, AN=0, AV=0, AC=0, AF=0, AI=0, SZ=0, SV=0, SS=0, BTF=0, MN=0, MV=0)
        self.mode1 = 0
        self.mode2 = 0
        self.pcstk = []
        self.loops = []           # [top, end, term(None=counter), count]
        self.lcntr = 0
        self.pc = 0x20005
        self.pending = None       # (target, remaining delay slots, push_return)
        self.halted = False
        self.run()

    # ---- registers / memory
    def rf(self, i):
        return (self.R[i] >> 8) & 0xFFFFFFFF          # 32-bit field

    def ff(self, i):
        """float input: RND32 clears the 8 LSBs -> 32-bit pattern."""
        assert self.mode1 & 0x10000
        return (self.R[i] >> 8) & 0xFFFFFFFF

    def wr(self, i, v32, lo=0):
        self.R[i] = ((v32 & 0xFFFFFFFF) << 8) | lo

    def dm_rd(self, a):
        a &= 0xFFFFFFFF
        if 0x400000 <= a < 0xC00000:
            if not self.fifo:
                raise RuntimeError('FIFO read while empty at %05X' % self.pc)
            return self.fifo.pop(0)
        if 0x1C00000 <= a < 0x1E00000:
            o = a - 0x1C00000
            if isinstance(self.ext, (bytes, bytearray)):
                return struct.unpack_from('<I', self.ext, o * 4)[0] if o * 4 + 4 <= len(self.ext) else 0
            return self.ext.get(o, 0)
        if 0x1400000 <= a < 0x1C00000:   # the board's buffer RAM (MAME copro_sharc_buffer: word & 0x7FFF)
            return self.dm.get(('buf', a & 0x7FFF), 0)
        if not (0x20000 <= a < 0x40000 or a < 0x100):
            raise RuntimeError('read from unmapped DM %08X at %05X' % (a, self.pc))
        return self.dm.get(a, 0)

    def dm_wr(self, a, v):
        a &= 0xFFFFFFFF
        if 0xC00000 <= a < 0x1400000:
            self.out.append(v & 0xFFFFFFFF)
            return
        if 0x1400000 <= a < 0x1C00000:
            self.dm[('buf', a & 0x7FFF)] = v & 0xFFFFFFFF
            return
        if not (0x20000 <= a < 0x40000 or a < 0x100):
            raise RuntimeError('write to unmapped DM %08X at %05X' % (a, self.pc))
        self.dm[a] = v & 0xFFFFFFFF

    def ureg_rd(self, c):
        if c < 0x10:
            return self.R[c]          # 40-bit
        g, i = c >> 4, c & 15
        if g == 1: return self.I[i]
        if g == 2: return self.M[i]
        if g == 3: return self.L[i]
        if g == 4: return self.B[i]
        if c == 0x7C: return self.astat_val()
        if c == 0x7B: return self.mode1
        raise NotImplementedError('ureg read %02X at %05X' % (c, self.pc))

    def ureg_wr(self, c, v, from40=False):
        """v: 40-bit if from40 (register move), else 32-bit data."""
        if c < 0x10:
            self.R[c] = v if from40 else (v & 0xFFFFFFFF) << 8
            return
        v32 = (v >> 8) & 0xFFFFFFFF if from40 else v & 0xFFFFFFFF
        g, i = c >> 4, c & 15
        if g == 1: self.I[i] = v32; return
        if g == 2: self.M[i] = v32; return
        if g == 3: self.L[i] = v32; assert v32 == 0, 'circular buffer'; return
        if g == 4: self.B[i] = v32; self.I[i] = v32; return
        if c == 0x7B: self.mode1 = v32; assert v32 == 0x18000, hex(v32); return
        if c == 0x7A: self.mode2 = v32; return
        raise NotImplementedError('ureg write %02X at %05X' % (c, self.pc))

    def ureg_mem(self, c):
        """value stored to 32-bit memory."""
        v = self.ureg_rd(c)
        return (v >> 8) & 0xFFFFFFFF if c < 0x10 else v & 0xFFFFFFFF

    def astat_val(self):
        return self.astat

    # ---- conditions (Table 3.2, ALUSAT = MODE1 bit 13)
    def cond(self, c, term=False):
        f = self.f
        sat = (self.mode1 >> 13) & 1
        lt = ((not f['AF']) and (f['AN'] ^ (f['AV'] and not sat))) or (f['AF'] and f['AN'] and not f['AZ'])
        le = ((not f['AF']) and (f['AN'] ^ (f['AV'] and not sat))) or (f['AF'] and f['AN']) or f['AZ']
        base = c & 15
        if c == 31:
            return not term
        if base == 15:
            r = self.loops and self.loops[-1][3] == 1  # CURLCNTR == 1
            return (not r) if (c == 15 and not term) else bool(r)
        v = {0: f['AZ'], 1: lt, 2: le, 3: f['AC'], 4: f['AV'], 5: f['MV'], 6: f['MN'], 7: f['SV'],
             8: f['SZ'], 9: not self.fifo, 10: 0, 11: 0, 12: 0, 13: f['BTF'], 14: 1}[base]
        return bool(v) if c < 16 else not v

    def uses_flag0(self, w):
        top, op = bits(w, 47, 45), bits(w, 44, 40)
        c = bits(w, 37, 33)
        if top == 0 and op in (6, 7) and c in (9, 25):
            return True
        if top == 0 and op == 14 and c in (9, 25):
            return True
        return False

    # ---- ALU / multiplier / shifter
    def setf_float(self, r, ai=0):
        z = (r & 0x7FFFFFFF) == 0
        self.f.update(AZ=int(z), AN=r >> 31, AV=int((r & 0x7FFFFFFF) == NORM_MAX), AC=0, AF=1, AI=ai)

    def setf_fix(self, r, av=0, ac=0):
        self.f.update(AZ=int(r == 0), AN=(r >> 31) & 1, AV=av, AC=ac, AF=0, AI=0)

    def alu(self, op, n, x, y, writes):
        R = self.R
        if op in (0x01, 0x02, 0x29, 0x2A, 0x22):
            a = self.rf(x)
            sa = a - (1 << 32) if a >> 31 else a
            if op == 0x01:
                b = self.rf(y); sb = b - (1 << 32) if b >> 31 else b; s = sa + sb; u = a + b
            elif op == 0x02:
                b = self.rf(y); sb = b - (1 << 32) if b >> 31 else b; s = sa - sb; u = a + ((~b) & 0xFFFFFFFF) + 1
            elif op == 0x29:
                s = sa + 1; u = a + 1
            elif op == 0x2A:
                s = sa - 1; u = a + 0xFFFFFFFF
            else:
                s = -sa; u = ((~a) & 0xFFFFFFFF) + 1
            r = s & 0xFFFFFFFF
            assert not (self.mode1 >> 13) & 1
            writes.append(('R', n, r << 8))
            self.setf_fix(r, av=int(not (-(1 << 31) <= s < (1 << 31))), ac=(u >> 32) & 1)
            return
        if op in (0x40, 0x41, 0x42, 0x21):
            a, b = self.rf(x), self.rf(y)
            r = {0x40: a & b, 0x41: a | b, 0x42: a ^ b, 0x21: a}[op]
            writes.append(('R', n, r << 8)); self.setf_fix(r); return
        if op == 0x0A:  # COMP fixed
            a, b = self.rf(x), self.rf(y)
            sa = a - (1 << 32) if a >> 31 else a
            sb = b - (1 << 32) if b >> 31 else b
            self.f.update(AZ=int(sa == sb), AN=int(sa < sb), AV=0, AC=0, AF=0, AI=0)
            return
        if op == 0x8A:  # COMP float
            a, b = flush(self.ff(x)), flush(self.ff(y))
            if is_nan(a) or is_nan(b):
                self.f.update(AZ=0, AN=0, AV=0, AC=0, AF=1, AI=1); return
            va = val(a) if not is_inf(a) else (1 if a >> 31 == 0 else -1) * Fraction(10) ** 99
            vb = val(b) if not is_inf(b) else (1 if b >> 31 == 0 else -1) * Fraction(10) ** 99
            self.f.update(AZ=int(va == vb), AN=int(va < vb), AV=0, AC=0, AF=1, AI=0)
            return
        if op in (0x81, 0x82):
            r = f_add(self.ff(x), self.ff(y), sub=(op == 0x82))
            writes.append(('R', n, r << 8)); self.setf_float(r); return
        if op in (0xA2, 0xB0, 0xA1):
            a = flush(self.ff(x))
            r = ONES32 if is_nan(a) else {0xA2: a ^ 0x80000000, 0xB0: a & 0x7FFFFFFF, 0xA1: a}[op]
            writes.append(('R', n, r << 8)); self.setf_float(r); return
        if op == 0xE0:
            a, b = flush(self.ff(x)), flush(self.ff(y))
            r = ONES32 if is_nan(a) or is_nan(b) else (a & 0x7FFFFFFF) | (b & 0x80000000)
            writes.append(('R', n, r << 8)); self.setf_float(r); return
        if op == 0xC4:
            r = self.recips(flush(self.ff(x)))
            writes.append(('R', n, r << 8)); self.setf_float(r); return
        if op == 0xC5:
            r = self.rsqrts(flush(self.ff(x)))
            writes.append(('R', n, r << 8)); self.setf_float(r); return
        if op == 0xC1:  # LOGB, ALUSAT off
            a = flush(self.ff(x))
            if is_nan(a): r = ONES32
            elif is_inf(a): r = 0x7F800000
            elif (a & 0x7FFFFFFF) == 0: r = 0xFF800000
            else: r = (((a >> 23) & 0xFF) - 127) & 0xFFFFFFFF
            writes.append(('R', n, r << 8)); self.setf_fix(r); return
        if op == 0xC9:  # FIX, TRUNC=1 -> toward -inf
            a = flush(self.ff(x))
            if is_nan(a) or is_inf(a):
                r = ONES32
            else:
                v = val(a)
                q = v.numerator // v.denominator  # floor
                r = ONES32 if not (-(1 << 31) <= q < (1 << 31)) else q & 0xFFFFFFFF
            writes.append(('R', n, r << 8)); self.setf_fix(r); return
        if op == 0xCA:  # FLOAT -> 40-bit, toward zero
            a = self.rf(x)
            s = a - (1 << 32) if a >> 31 else a
            writes.append(('R', n, self.float40(s))); self.f.update(AZ=int(s == 0), AN=int(s < 0), AV=0, AC=0, AF=1, AI=0)
            return
        raise NotImplementedError('ALU op %02X at %05X' % (op, self.pc))

    @staticmethod
    def float40(s):
        if s == 0:
            return 0
        sg = 1 if s < 0 else 0
        m = abs(s)
        e = m.bit_length() - 1                 # value = m, exponent e
        if e > 31:
            m >>= (e - 31)
        else:
            m <<= (31 - e)                     # 32-bit significand incl. hidden bit (exact for 32-bit ints)
        return (sg << 39) | ((e + 127) << 31) | (m & 0x7FFFFFFF)

    def recips(self, a):
        if is_nan(a): return ONES32
        s = a & 0x80000000
        if (a & 0x7FFFFFFF) == 0: return s | 0x7F800000
        e = ((a >> 23) & 0xFF) - 127
        if e > 125: return s
        return s | ((-e - 1 + 127) << 23) | RECIPS[(a & 0x7FFFFF) >> 16]

    def rsqrts(self, a):
        if is_nan(a) or a > 0x80000000: return ONES32
        s = a & 0x80000000
        if (a & 0x7FFFFFFF) == 0: return s | 0x7F800000
        if a == 0x7F800000: return 0
        e = ((a >> 23) & 0xFF) - 127
        return ((-(e // 2) - 1 + 127) << 23) | RSQRTS[(a & 0xFFFFFF) >> 17]

    def mul(self, op, n, x, y, writes):
        if op == 0x30:
            r = f_mul(self.ff(x), self.ff(y))
            self.f['MN'] = r >> 31   # Appendix B p555; -0 counted by its sign bit (not stated)
            writes.append(('R', n, r << 8))
            return
        raise NotImplementedError('MUL op %02X at %05X' % (op, self.pc))

    def shift(self, op, n, x, amt, writes):
        a = self.rf(x)
        if op in (0x00, 0x04):
            if amt >= 32:
                r = 0
            elif amt <= -32:
                r = 0 if op == 0 else (0xFFFFFFFF if a >> 31 else 0)
            elif amt >= 0:
                r = (a << amt) & 0xFFFFFFFF
            elif op == 0:
                r = a >> -amt
            else:
                r = ((a - (1 << 32) if a >> 31 else a) >> -amt) & 0xFFFFFFFF
            writes.append(('R', n, r << 8))
            self.f.update(SZ=int(r == 0), SV=int(amt > 0 and a != 0), SS=0)
            return
        if op == 0xCC:  # BTST
            if 0 <= amt <= 31:
                self.f.update(SZ=int(not (a >> amt) & 1), SV=0, SS=0)
            else:
                self.f.update(SZ=1, SV=1, SS=0)
            return
        raise NotImplementedError('SHIFT op %02X at %05X' % (op, self.pc))

    def compute(self, c, writes):
        if c == 0:
            return
        if not (c >> 22) & 1:
            cu, op, n, x, y = bits(c, 21, 20), bits(c, 19, 12), bits(c, 11, 8), bits(c, 7, 4), bits(c, 3, 0)
            if cu == 0:
                return self.alu(op, n, x, y, writes)
            if cu == 1:
                return self.mul(op, n, x, y, writes)
            if cu == 2:
                a = self.rf(y)
                return self.shift(op, n, x, a - (1 << 32) if a >> 31 else a, writes)
            raise NotImplementedError
        op = bits(c, 21, 16)
        m, a = bits(c, 15, 12), bits(c, 11, 8)
        xm, ym, xa, ya = bits(c, 7, 6), 4 + bits(c, 5, 4), 8 + bits(c, 3, 2), 12 + bits(c, 1, 0)
        if op in (0x18, 0x19, 0x1D):
            pr = f_mul(self.ff(xm), self.ff(ym))
            self.f['MN'] = pr >> 31
            if op == 0x1D:
                a0 = flush(self.ff(xa))
                sr = ONES32 if is_nan(a0) else a0 & 0x7FFFFFFF
            else:
                sr = f_add(self.ff(xa), self.ff(ya), sub=(op == 0x19))
            writes.append(('R', m, pr << 8))
            writes.append(('R', a, sr << 8))
            self.setf_float(sr)
            return
        raise NotImplementedError('MF op %02X at %05X' % (op, self.pc))

    # ---- sequencer
    def run(self, limit=None):
        limit = limit or self.limit
        while limit:
            limit -= 1
            if self.halted:
                return
            w = self.pm[self.pc]
            if self.uses_flag0(w) and not self.fifo:
                return
            self.step(w)
        raise RuntimeError('step limit at %05X' % self.pc)

    def next_seq(self, pc):
        """address after pc when no branch: applies the loop end test (pops a finished loop)."""
        while self.loops and self.loops[-1][1] == pc:
            top, end, term, cnt = self.loops[-1]
            if term is None:
                if cnt == 1:
                    self.loops.pop(); self.pcstk.pop(); continue
                self.loops[-1][3] = (cnt - 1) & 0xFFFFFFFF   # 0 runs 2^32 times (manual 3.5.3.2)
                return top
            if self.cond(term, term=True):
                self.loops.pop(); self.pcstk.pop(); continue
            return top
        return pc + 1

    def step(self, w):
        pc = self.pc
        COVER.add(pc)
        top, op = bits(w, 47, 45), bits(w, 44, 40)
        writes = []
        branch = None   # (target, delayed, kind)
        if top == 1:  # type 1
            c = bits(w, 22, 0)
            dmi, dmm, pmi, pmm = bits(w, 43, 41), bits(w, 40, 38), 8 + bits(w, 32, 30), 8 + bits(w, 29, 27)
            dd, pd = bits(w, 36, 33), bits(w, 26, 23)
            raise NotImplementedError('type 1 at %05X' % pc)
        elif top == 2:  # type 3
            u, i, m, cnd, g, d, ur = bits(w, 44, 44), bits(w, 43, 41), bits(w, 40, 38), bits(w, 37, 33), bits(w, 32, 32), bits(w, 31, 31), bits(w, 30, 23)
            assert g == 0
            if self.cond(cnd):
                self.compute(bits(w, 22, 0), writes)
                addr = self.I[i] if u else (self.I[i] + self.M[m]) & 0xFFFFFFFF
                if d:
                    self.dm_wr(addr, self.ureg_mem(ur))
                else:
                    writes.append(('U', ur, self.dm_rd(addr)))
                if u:
                    self.I[i] = (self.I[i] + self.M[m]) & 0xFFFFFFFF
        elif top == 3 and not bits(w, 44, 44):  # type 4
            i, g, d, u, cnd, data, dr = bits(w, 43, 41), bits(w, 40, 40), bits(w, 39, 39), bits(w, 38, 38), bits(w, 37, 33), sext(bits(w, 32, 27), 6), bits(w, 26, 23)
            assert g == 0
            if self.cond(cnd):
                self.compute(bits(w, 22, 0), writes)
                addr = self.I[i] if u else (self.I[i] + data) & 0xFFFFFFFF
                if d:
                    self.dm_wr(addr, self.rf(dr))
                else:
                    writes.append(('R', dr, self.dm_rd(addr) << 8))
                if u:
                    self.I[i] = (self.I[i] + data) & 0xFFFFFFFF
        elif top == 3:  # type 5
            src, cnd, dst = bits(w, 43, 36), bits(w, 35, 31), bits(w, 30, 23)
            if self.cond(cnd):
                v = self.ureg_rd(src)
                self.compute(bits(w, 22, 0), writes)
                writes.append(('U40' if src < 0x10 else 'U', dst, v))
        elif top == 4 and not bits(w, 44, 44):  # type 6 with data access (I post-modified by M)
            i, m, cnd, g, d, dr = bits(w, 43, 41), bits(w, 40, 38), bits(w, 37, 33), bits(w, 32, 32), bits(w, 31, 31), bits(w, 26, 23)
            assert g == 0
            if self.cond(cnd):
                sop, data, n, x = bits(w, 21, 16) << 2, bits(w, 15, 8), bits(w, 7, 4), bits(w, 3, 0)
                self.shift(sop, n, x, sext(data, 8) if sop in (0, 4) else data, writes)
                if d:
                    self.dm_wr(self.I[i], self.rf(dr))
                else:
                    writes.append(('R', dr, self.dm_rd(self.I[i]) << 8))
                self.I[i] = (self.I[i] + self.M[m]) & 0xFFFFFFFF
        elif top == 4 and bits(w, 44, 44):  # type 16
            i, m, g = bits(w, 43, 41), bits(w, 40, 38), bits(w, 37, 37)
            assert g == 0
            self.dm_wr(self.I[i], bits(w, 31, 0))
            self.I[i] = (self.I[i] + self.M[m]) & 0xFFFFFFFF
        elif top == 5:  # type 15
            g, i, d, ur, data = bits(w, 44, 44), bits(w, 43, 41), bits(w, 40, 40), bits(w, 39, 32), bits(w, 31, 0)
            assert g == 0
            addr = (self.I[i] + data) & 0xFFFFFFFF
            if d:
                self.dm_wr(addr, self.ureg_mem(ur))
            else:
                writes.append(('U', ur, self.dm_rd(addr)))
        elif top == 0:
            cnd = bits(w, 37, 33)
            if op == 0:
                pass
            elif op == 1:
                if self.cond(cnd):
                    self.compute(bits(w, 22, 0), writes)
            elif op == 4:  # type 7: IF cond compute, MODIFY (I, M): I += M (manual A-26)
                if self.cond(cnd):
                    self.compute(bits(w, 22, 0), writes)
                    g, i, m = bits(w, 38, 38), bits(w, 32, 30), bits(w, 29, 27)
                    self.I[i + 8 * g] = (self.I[i + 8 * g] + self.M[m + 8 * g]) & 0xFFFFFFFF
            elif op == 2:  # shiftimm, no data access
                if self.cond(cnd):
                    sop, data, n, x = bits(w, 21, 16) << 2, bits(w, 15, 8), bits(w, 7, 4), bits(w, 3, 0)
                    self.shift(sop, n, x, sext(data, 8) if sop in (0, 4) else data, writes)
            elif op in (6, 7):
                b, a, j, ci = bits(w, 39, 39), bits(w, 38, 38), bits(w, 26, 26), bits(w, 24, 24)
                if self.cond(cnd):
                    t = bits(w, 23, 0) if op == 6 else (pc + sext(bits(w, 23, 0), 24)) & 0xFFFFFF
                    branch = (t, j, 'call' if b else ('jumpla' if a else 'jump'))
                elif j:
                    pass
            elif op in (8, 9):
                b, la, j, e = bits(w, 39, 39), bits(w, 38, 38), bits(w, 26, 26), bits(w, 25, 25)
                assert not bits(w, 24, 24)
                ok = self.cond(cnd)
                if ok:
                    t = ((self.I[8 + bits(w, 32, 30)] + self.M[8 + bits(w, 29, 27)]) & 0xFFFFFF) if op == 8 else                         (pc + sext(bits(w, 32, 27), 6)) & 0xFFFFFF
                    branch = (t, j, 'call' if b else ('jumpla' if la else 'jump'))
                if bits(w, 22, 0) and ok != bool(e):
                    self.compute(bits(w, 22, 0), writes)
            elif op == 10:
                j = bits(w, 26, 26)
                assert not bits(w, 24, 24)
                ok = self.cond(cnd)
                if ok:
                    branch = (None, j, 'rts')
                if bits(w, 22, 0) and ok != bool(bits(w, 25, 25)):
                    self.compute(bits(w, 22, 0), writes)
            elif op == 12:
                cnt, rel = bits(w, 39, 24), sext(bits(w, 23, 0), 24)
                self.pcstk.append(pc + 1)
                self.loops.append([pc + 1, pc + rel, None, cnt])
            elif op == 13:
                rel = sext(bits(w, 23, 0), 24)
                cnt = self.ureg_mem(bits(w, 39, 32))
                self.pcstk.append(pc + 1)
                self.loops.append([pc + 1, pc + rel, None, cnt])
            elif op == 22:  # MODIFY (I, data)
                assert not bits(w, 39, 39)
                g, i = bits(w, 38, 38), bits(w, 34, 32)
                r = i + 8 * g
                self.I[r] = (self.I[r] + (bits(w, 31, 0) if not g else bits(w, 31, 0) & 0xFFFFFF)) & 0xFFFFFFFF
            elif op == 14:
                rel = sext(bits(w, 23, 0), 24)
                self.pcstk.append(pc + 1)
                self.loops.append([pc + 1, pc + rel, cnd, 0])
            elif op == 15:
                self.ureg_wr(bits(w, 39, 32), bits(w, 31, 0))
            elif op >> 2 == 4:  # type 14
                g, d, ur, addr = bits(w, 41, 41), bits(w, 40, 40), bits(w, 39, 32), bits(w, 31, 0)
                assert g == 0
                if d:
                    self.dm_wr(addr, self.ureg_mem(ur))
                else:
                    writes.append(('U', ur, self.dm_rd(addr)))
            elif op == 20:
                bop, sreg, data = bits(w, 39, 37), 0x70 | bits(w, 35, 32), bits(w, 31, 0)
                assert sreg == 0x7C and bop in (0, 1, 4)
                if bop == 4:
                    self.f['BTF'] = int((self.astat & data) == data)
                else:
                    self.astat = self.astat | data if bop == 0 else self.astat & ~data
                if self.astat & 0x200000:      # FLAG2 set: copro reports an error and stops
                    self.halted = True
            else:
                raise NotImplementedError('op %d at %05X' % (op, pc))
        else:
            raise NotImplementedError('top %d at %05X' % (top, pc))
        for kind, r, v in writes:
            if kind == 'R':
                self.R[r] = v
            elif kind == 'U40':
                self.ureg_wr(r, v, from40=True)
            else:
                self.ureg_wr(r, v)
        # sequencing
        if self.pending:
            t, left, kind = self.pending
            if left == 1:
                self.pending = None
                self.do_branch(t, kind, pc + 1)
                return
            self.pending = (t, left - 1, kind)
            self.pc = pc + 1
            return
        if branch:
            t, j, kind = branch
            if j:
                self.pending = (t, 2, kind)
                self.pc = pc + 1
                self.ret_after = pc + 3
                return
            self.ret_after = self.next_seq(pc)
            self.do_branch(t, kind, None)
            return
        self.pc = self.next_seq(pc)

    def do_branch(self, t, kind, _):
        if kind == 'call':
            self.pcstk.append(('ret', self.ret_after))
            self.pc = t
        elif kind == 'rts':
            r = self.pcstk.pop()
            assert isinstance(r, tuple), 'RTS popped a loop entry'
            self.pc = r[1]
        elif kind == 'jumpla':
            self.loops.pop(); self.pcstk.pop()
            self.pc = t
        else:
            self.pc = t

    def push(self, w):
        self.fifo.append(w & 0xFFFFFFFF)
        self.out = []
        self.run()
        return self.out


# ---------------------------------------------------------------- comparison against the C HLE
NIN = [0, 0, 0, 0, 0, 0, 12, 0, 2, 2, 2, 2, 2, 1, 1, 1,
       1, 1, 1, 1, 2, 2, 0, 0, 3, 4, 0, 0, 0, 3, 3, 12,
       1, 1, 1, 2, 6, 3, 6, 0, 6, 0, 0, 0, 1, 3, 3, 0,
       1, 0, 0, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
       0, 3, 1, 1, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
INT_ARGS = {0x12: [0], 0x13: [0], 0x20: [0], 0x21: [0], 0x22: [0], 0x44: [3, 4]}
EDGE = [0, 0x80000000, 0x3F800000, 0xBF800000, 0x00000001, 0x00400000, 0x7F800000, 0xFF800000,
        0x7FC00000, 0x7F7FFFFF, 0x00800000, 0x40490FDB, 0x3FC90FDB, 0xC0490FDB,
        0, 0x80000000, 0x40000000, 0x3F000000, 0x0DA24260, 0x7149F2CA, 0xFF7FFFFF, 0x34000000]
EDGE_P = 0.05
COVER = set()


def rnd_float(rng):
    k = rng.random()
    if k < EDGE_P:
        return rng.choice(EDGE)
    if k < 0.75:
        v = rng.uniform(-4, 4)
    elif k < 0.9:
        v = rng.uniform(-3000, 3000)
    else:
        v = rng.choice([1, -1]) * 10 ** rng.uniform(-30, 30)
    return struct.unpack('<I', struct.pack('<f', v))[0]


def cmd_word(n):
    return (n << 23) | (n << 8) | n


def make_stream(rng, cmds, n):
    out, seq = [0], []   # start-up word
    for _ in range(n):
        c = rng.choice(cmds)
        seq.append((c, len(out)))
        out.append(cmd_word(c))
        for k in range(NIN[c]):
            if k in INT_ARGS.get(c, []):
                out.append(rng.randrange(0, 1 << 16) if c != 0x44 else rng.randrange(0, 4))
            else:
                out.append(rnd_float(rng))
        out.append('dump')
    return out, seq


def run_c(exe, stream, extfile=None):
    txt = '\n'.join(x if isinstance(x, str) else '%08X' % x for x in stream) + '\n'
    p = subprocess.run([exe] + ([extfile] if extfile else []), input=txt, capture_output=True, text=True, check=True)
    if p.stderr.strip():
        print('C program stderr: ' + p.stderr.strip().replace('\n', ' | ')[:400])
    res, cur = [], []
    for ln in p.stdout.splitlines():
        if ln.startswith('out '):
            cur.append(int(ln[4:], 16))
        elif ln.startswith('dump'):
            res.append((cur, [int(x, 16) for x in ln.split()[1:]]))
            cur = []
    return res


def run_sim(pm, stream, ext=None):
    s = Sim(pm, ext)
    res, cur = [], []
    for x in stream:
        if x == 'dump':
            res.append((cur, [s.dm.get(0x30100 + i, 0) for i in range(0x300)]))
            cur = []
        else:
            cur += s.push(x)
    return res


def main_generic(a):
    """--prog IMAGE:BASE:COUNT:TABLEN:WAIT [--extimg FILE]: any copro program. The stream is built by running
    the interpreter: after each command word, values are added until the program is back at its main wait
    (WAIT = the DO UNTIL NOT FLAG0_IN of the dispatch loop)."""
    exe = a[a.index('--compare') + 1]
    img, base, count, tn, wait = a[a.index('--prog') + 1].rsplit(':', 4)
    base, count, tn, wait = int(base, 16), int(count, 16), int(tn, 0), int(wait, 16)
    n = int(a[a.index('--n') + 1]) if '--n' in a else 300
    seed = int(a[a.index('--seed') + 1]) if '--seed' in a else 1
    global EDGE_P
    if '--edge' in a:
        EDGE_P = float(a[a.index('--edge') + 1])
    cmds = [int(x, 16) for x in a[a.index('--cmd') + 1:]] if '--cmd' in a else list(range(tn))
    pm = load(open(img, 'rb').read(), base, count)
    extfile = a[a.index('--extimg') + 1] if '--extimg' in a else None
    ext = open(extfile, 'rb').read() if extfile else None
    rng = random.Random(seed)
    word = (lambda c: c) if '--plaincmd' in a else cmd_word   # --plaincmd: the command word is just n
    gen = Sim(pm, ext, limit=3000000)
    stream, seq, skipped = [0x08], [], {}
    gen.push(0x08)
    for _ in range(n):
        c = rng.choice(cmds)
        snap = (gen.__dict__.copy(), list(gen.R), list(gen.I), list(gen.M), dict(gen.dm), list(gen.fifo), [list(l) for l in gen.loops], list(gen.pcstk))
        part = [word(c)]
        try:
            gen.push(word(c))
            k = 0
            while gen.pc != wait and not gen.halted:
                v = rng.randrange(0, 17) if rng.random() < 0.4 else rnd_float(rng)
                part.append(v); gen.push(v); k += 1
                if k > 64:
                    raise RuntimeError('more than 64 inputs')
        except RuntimeError as e:   # step limit or too many inputs: undo, skip this draw
            d, R, I, M, dm, fifo, loops, pcstk = snap
            gen.__dict__.update(d); gen.R, gen.I, gen.M, gen.dm, gen.fifo, gen.loops, gen.pcstk = R, I, M, dm, fifo, loops, pcstk
            skipped[c] = skipped.get(c, 0) + 1
            continue
        if gen.halted:
            raise SystemExit('command %02X halted the copro (args %s)' % (c, part))
        seq.append((c, len(stream)))
        stream += part + ['dump']
    rc, rs = run_c(exe, stream, extfile), run_sim(pm, stream, ext)
    bad = {}
    first = None
    for k, ((oc, dc), (os_, ds)) in enumerate(zip(rc, rs)):
        c, at = seq[k]
        if (oc != os_ or dc != ds) and first is None:
            first = k
            print('first mismatch at command %d (cmd %02X)' % (k, c))
        if oc != os_ or dc != ds:
            if c not in bad:
                end = stream.index('dump', at)
                diff = [j for j in range(len(dc)) if dc[j] != ds[j]][:4]
                bad[c] = 'args [%s] out C=%s sim=%s dm %s' % (' '.join('%08X' % v for v in stream[at + 1:end]),
                    ' '.join('%08X' % v for v in oc), ' '.join('%08X' % v for v in os_),
                    ' '.join('%05X C=%08X sim=%08X' % (0x30100 + j, dc[j], ds[j]) for j in diff))
    print('commands run: %d (%d with outputs, %d draws skipped: %s); C vs sim mismatching commands: %d' % (
        len(rc), sum(1 for o, _ in rc if o), sum(skipped.values()), ' '.join('%02X:%d' % kv for kv in sorted(skipped.items())), len(bad)))
    for c in sorted(bad):
        print('  cmd %02X: %s' % (c, bad[c]))
    if '--coverage' in a:
        from sharccrawl import crawl, table_entries
        reach = crawl(pm, [0x20005] + table_entries(pm, 0x30000, tn))
        miss = sorted(reach - COVER)
        print('coverage: %d of %d reachable words executed' % (len(reach & COVER), len(reach)))
        runs = []
        for x in miss:
            if runs and x == runs[-1][1] + 1: runs[-1][1] = x
            else: runs.append([x, x])
        print('  not executed: ' + ' '.join('%05X-%05X' % (u, v) if u != v else '%05X' % u for u, v in runs))
    return 1 if bad else 0


def main():
    a = sys.argv[1:]
    if '--prog' in a:
        return main_generic(a)
    exe = a[a.index('--compare') + 1]
    n = int(a[a.index('--n') + 1]) if '--n' in a else 300
    global EDGE_P
    if '--edge' in a:
        EDGE_P = float(a[a.index('--edge') + 1])
    seed = int(a[a.index('--seed') + 1]) if '--seed' in a else 1
    cmds = [int(x, 16) for x in a[a.index('--cmd') + 1:]] if '--cmd' in a else \
        [i for i in range(0x50) if i not in (0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0x3A, 0x3B, 0x3C, 0x3D, 0x3E, 0x3F, 0x40, 0x44)]
    pm = load(open(os.path.join(ROOT, 'work', 'prog_slave.bin'), 'rb').read(), 0x9E60, 0x1000)
    rng = random.Random(seed)
    stream, seq = make_stream(rng, cmds, n)
    if '--bad' in a:   # a mismatching command word part way: both must stop answering
        k = stream.index('dump', len(stream) // 2) + 1
        nd = stream[:k].count('dump')
        stream[k:k] = [0x0A001415, 'dump']
        seq.insert(nd, (0x14, k))
        for j in range(nd + 1, len(seq)):
            seq[j] = (seq[j][0], seq[j][1] + 2)
    extfile, ext = None, None
    if '--ext' in a:   # synthetic external DM: 4 index entries (n*8), plane records, 6 words at 0
        ext = {}
        for i in range(0x4000):
            ext[i] = rnd_float(rng)
        for nidx in range(4):
            ext[nidx * 8] = rng.choice([8, 12, 16, 24, 32]) * 4 + 0x80 * 4 * nidx
        extfile = os.path.join(ROOT, 'work', 'ext_test.bin')
        open(extfile, 'wb').write(struct.pack('<%dI' % 0x4000, *[ext[i] for i in range(0x4000)]))
    rc, rs = run_c(exe, stream, extfile), run_sim(pm, stream, ext)
    bad = {}
    for k, ((oc, dc), (os_, ds)) in enumerate(zip(rc, rs)):
        c, at = seq[k]
        # 0x30145-0x3015C: scratch the copro passes results through; never read before written
        dc = [v for j, v in enumerate(dc) if not 0x45 <= j < 0x5D]
        ds = [v for j, v in enumerate(ds) if not 0x45 <= j < 0x5D]
        if oc != os_ or dc != ds:
            if c not in bad:
                diff = [j for j in range(len(dc)) if dc[j] != ds[j]][:4]
                args = ' '.join('%08X' % v for v in stream[at + 1:at + 1 + NIN[c]])
                bad[c] = 'args [@ARGS@] step %d out C=%s sim=%s dm diffs %s' % (
                    k, ' '.join('%08X' % v for v in oc), ' '.join('%08X' % v for v in os_),
                    ' '.join('%05X C=%08X sim=%08X' % (0x30100 + j, dc[j], ds[j]) for j in diff))
                bad[c] = bad[c].replace('@ARGS@', args)
    print('commands run: %d (%d with outputs); C vs sim mismatching commands: %d' % (
        len(rc), sum(1 for o, _ in rc if o), len(bad)))
    for c in sorted(bad):
        print('  cmd %02X: %s' % (c, bad[c]))
    if '--coverage' in a:
        from sharccrawl import crawl, table_entries
        reach = crawl(pm, [0x20005] + table_entries(pm, 0x30000, 80))
        miss = sorted(reach - COVER)
        print('coverage: %d of %d reachable words executed' % (len(reach & COVER), len(reach)))
        runs, st = [], None
        for x in miss:
            if st is None or x != runs[-1][1] + 1:
                runs.append([x, x])
            else:
                runs[-1][1] = x
        print('  not executed: ' + ' '.join('%05X-%05X' % (u, v) if u != v else '%05X' % u for u, v in runs))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
