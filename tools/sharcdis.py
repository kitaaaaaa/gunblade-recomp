"""ADSP-2106x SHARC disassembler, written from the ADSP-2106x User's Manual rev 2.1
(docs/sharc-encoding-A.md = Appendix A instruction formats, docs/sharc-encoding-B.md = Appendix B
compute operations; both cite PDF pages).

usage:
  python tools/sharcdis.py <image> <base_hex> <count_words> [--start HEX] [--n N]
      image: a Model 2 i960 program image; base_hex: byte offset of the first 16-bit halfword of the
      SHARC host-boot data (3 halfwords per 48-bit word, least-significant halfword first:
      DMAC6 = 0xA1, manual 11.6.3); count_words: number of 48-bit words loaded (C6).
      Words are placed at PM 0x20000 (II6). --start/--n pick a PM range to print.
Library: load(image, base, count) -> {pm_addr: word48}; dis(word48, pc) -> text.

Readings that the manual does not state in words (marked 'inferred' in the reference files):
- 3-bit I/M fields with G=1 / PMI/PMM select I8-I15 / M8-M15 (stated only for type 19).
- type 18 SREG = low nibble of the 0x7_ system register codes.
- D bit: 0 = read, 1 = write (as DMD/PMD).
- multifunction 2-bit register fields: value n selects group base + n (R0+n, R4+n, R8+n, R12+n).
"""
import struct
import sys

COND = ['EQ', 'LT', 'LE', 'AC', 'AV', 'MV', 'MS', 'SV', 'SZ', 'FLAG0_IN', 'FLAG1_IN', 'FLAG2_IN',
        'FLAG3_IN', 'TF', 'BM', 'NOT LCE', 'NE', 'GE', 'GT', 'NOT AC', 'NOT AV', 'NOT MV', 'NOT MS',
        'NOT SV', 'NOT SZ', 'NOT FLAG0_IN', 'NOT FLAG1_IN', 'NOT FLAG2_IN', 'NOT FLAG3_IN', 'NOT TF',
        'NBM', 'TRUE']
TERM = COND[:15] + ['LCE'] + COND[16:31] + ['FOREVER']

UREG = {}
for i in range(16):
    UREG[i] = 'R%d' % i
    UREG[0x10 + i] = 'I%d' % i
    UREG[0x20 + i] = 'M%d' % i
    UREG[0x30 + i] = 'L%d' % i
    UREG[0x40 + i] = 'B%d' % i
UREG.update({0x60: 'FADDR', 0x61: 'DADDR', 0x63: 'PC', 0x64: 'PCSTK', 0x65: 'PCSTKP', 0x66: 'LADDR',
             0x67: 'CURLCNTR', 0x68: 'LCNTR', 0x70: 'USTAT1', 0x71: 'USTAT2', 0x79: 'IRPTL',
             0x7A: 'MODE2', 0x7B: 'MODE1', 0x7C: 'ASTAT', 0x7D: 'IMASK', 0x7E: 'STKY', 0x7F: 'IMASKP',
             0xDB: 'PX', 0xDC: 'PX1', 0xDD: 'PX2', 0xDE: 'TPERIOD', 0xDF: 'TCOUNT'})


def ureg(c):
    return UREG.get(c, 'UREG?%02X' % c)


def bits(w, hi, lo):
    return (w >> lo) & ((1 << (hi - lo + 1)) - 1)


def sext(v, n):
    return v - (1 << n) if v & (1 << (n - 1)) else v


# ---------------------------------------------------------------- compute field (Appendix B)
ALU_FIX = {0x01: 'R{n} = R{x} + R{y}', 0x02: 'R{n} = R{x} - R{y}', 0x05: 'R{n} = R{x} + R{y} + CI',
           0x06: 'R{n} = R{x} - R{y} + CI - 1', 0x09: 'R{n} = (R{x} + R{y})/2', 0x0A: 'COMP(R{x}, R{y})',
           0x25: 'R{n} = R{x} + CI', 0x26: 'R{n} = R{x} + CI - 1', 0x29: 'R{n} = R{x} + 1',
           0x2A: 'R{n} = R{x} - 1', 0x22: 'R{n} = -R{x}', 0x30: 'R{n} = ABS R{x}', 0x21: 'R{n} = PASS R{x}',
           0x40: 'R{n} = R{x} AND R{y}', 0x41: 'R{n} = R{x} OR R{y}', 0x42: 'R{n} = R{x} XOR R{y}',
           0x43: 'R{n} = NOT R{x}', 0x61: 'R{n} = MIN(R{x}, R{y})', 0x62: 'R{n} = MAX(R{x}, R{y})',
           0x63: 'R{n} = CLIP R{x} BY R{y}',
           0x81: 'F{n} = F{x} + F{y}', 0x82: 'F{n} = F{x} - F{y}', 0x91: 'F{n} = ABS (F{x} + F{y})',
           0x92: 'F{n} = ABS (F{x} - F{y})', 0x89: 'F{n} = (F{x} + F{y})/2', 0x8A: 'COMP(F{x}, F{y})',
           0xA2: 'F{n} = -F{x}', 0xB0: 'F{n} = ABS F{x}', 0xA1: 'F{n} = PASS F{x}', 0xA5: 'F{n} = RND F{x}',
           0xBD: 'F{n} = SCALB F{x} BY R{y}', 0xAD: 'R{n} = MANT F{x}', 0xC1: 'R{n} = LOGB F{x}',
           0xD9: 'R{n} = FIX F{x} BY R{y}', 0xC9: 'R{n} = FIX F{x}', 0xDD: 'R{n} = TRUNC F{x} BY R{y}',
           0xCD: 'R{n} = TRUNC F{x}', 0xDA: 'F{n} = FLOAT R{x} BY R{y}', 0xCA: 'F{n} = FLOAT R{x}',
           0xC4: 'F{n} = RECIPS F{x}', 0xC5: 'F{n} = RSQRTS F{x}', 0xE0: 'F{n} = F{x} COPYSIGN F{y}',
           0xE1: 'F{n} = MIN(F{x}, F{y})', 0xE2: 'F{n} = MAX(F{x}, F{y})', 0xE3: 'F{n} = CLIP F{x} BY F{y}'}

SHIFT = {0x00: 'R{n} = LSHIFT R{x} BY {s}', 0x20: 'R{n} = R{n} OR LSHIFT R{x} BY {s}',
         0x04: 'R{n} = ASHIFT R{x} BY {s}', 0x24: 'R{n} = R{n} OR ASHIFT R{x} BY {s}',
         0x08: 'R{n} = ROT R{x} BY {s}', 0xC4: 'R{n} = BCLR R{x} BY {s}', 0xC0: 'R{n} = BSET R{x} BY {s}',
         0xC8: 'R{n} = BTGL R{x} BY {s}', 0xCC: 'BTST R{x} BY {s}', 0x44: 'R{n} = FDEP R{x} BY {f}',
         0x64: 'R{n} = R{n} OR FDEP R{x} BY {f}', 0x4C: 'R{n} = FDEP R{x} BY {f} (SE)',
         0x6C: 'R{n} = R{n} OR FDEP R{x} BY {f} (SE)', 0x40: 'R{n} = FEXT R{x} BY {f}',
         0x48: 'R{n} = FEXT R{x} BY {f} (SE)', 0x80: 'R{n} = EXP R{x}', 0x84: 'R{n} = EXP R{x} (EX)',
         0x88: 'R{n} = LEFTZ R{x}', 0x8C: 'R{n} = LEFTO R{x}', 0x90: 'R{n} = FPACK F{x}',
         0x94: 'F{n} = FUNPACK R{x}'}

MOD2 = {(1, 1, 0, 0): 'SSI', (0, 1, 0, 0): 'SUI', (1, 0, 0, 0): 'USI', (0, 0, 0, 0): 'UUI',
        (1, 1, 1, 0): 'SSF', (0, 1, 1, 0): 'SUF', (1, 0, 1, 0): 'USF', (0, 0, 1, 0): 'UUF',
        (1, 1, 1, 1): 'SSFR', (0, 1, 1, 1): 'SUFR', (1, 0, 1, 1): 'USFR', (0, 0, 1, 1): 'UUFR'}
# MOD2 key = (x signed, y signed, fractional, round); opcode bit5 = y, bit4 = x, bit3 = f, bit0 = r


def mul(op, n, x, y):
    if op == 0x30:
        return 'F%d = F%d * F%d' % (n, x, y)
    if op == 0x14:
        return 'MRF = 0'
    if op == 0x16:
        return 'MRB = 0'
    top = op >> 6
    if top:
        m = MOD2.get(((op >> 4) & 1, (op >> 5) & 1, (op >> 3) & 1, op & 1), '?mod2')
        d = (op >> 1) & 3
        prod = 'R%d * R%d (%s)' % (x, y, m)
        if top == 1:
            dst = {0: 'R%d' % n, 2: 'MRF', 3: 'MRB'}.get(d)
            return '%s = %s' % (dst, prod) if dst else 'MUL?%02X' % op
        mr = 'MRB' if d & 1 else 'MRF'
        dst = mr if d & 2 else 'R%d' % n
        return '%s = %s %s %s' % (dst, mr, '+' if top == 2 else '-', prod)
    if op >> 4 == 0:  # 0000 fddx  SAT
        mod1 = {(0, 1): 'SI', (0, 0): 'UI', (1, 1): 'SF', (1, 0): 'UF'}[((op >> 3) & 1, op & 1)]
        d = (op >> 1) & 3
        src = 'MRB' if d & 1 else 'MRF'
        dst = src if d & 2 else 'R%d' % n
        return '%s = SAT %s (%s)' % (dst, src, mod1)
    if op >> 3 == 0x3:  # 0001 1ddx RND
        mod1 = 'SF' if op & 1 else 'UF'
        d = (op >> 1) & 3
        src = 'MRB' if d & 1 else 'MRF'
        dst = src if d & 2 else 'R%d' % n
        return '%s = RND %s (%s)' % (dst, src, mod1)
    return 'MUL?%02X' % op


MF = {0x04: ('{m} = {xm} * {ym} (SSFR)', '{a} = {xa} + {ya}'), 0x05: ('{m} = {xm} * {ym} (SSFR)', '{a} = {xa} - {ya}'),
      0x06: ('{m} = {xm} * {ym} (SSFR)', '{a} = ({xa} + {ya})/2'),
      0x08: ('MRF = MRF + {xm} * {ym} (SSF)', '{a} = {xa} + {ya}'), 0x09: ('MRF = MRF + {xm} * {ym} (SSF)', '{a} = {xa} - {ya}'),
      0x0A: ('MRF = MRF + {xm} * {ym} (SSF)', '{a} = ({xa} + {ya})/2'),
      0x0C: ('{m} = MRF + {xm} * {ym} (SSFR)', '{a} = {xa} + {ya}'), 0x0D: ('{m} = MRF + {xm} * {ym} (SSFR)', '{a} = {xa} - {ya}'),
      0x0E: ('{m} = MRF + {xm} * {ym} (SSFR)', '{a} = ({xa} + {ya})/2'),
      0x10: ('MRF = MRF - {xm} * {ym} (SSF)', '{a} = {xa} + {ya}'), 0x11: ('MRF = MRF - {xm} * {ym} (SSF)', '{a} = {xa} - {ya}'),
      0x12: ('MRF = MRF - {xm} * {ym} (SSF)', '{a} = ({xa} + {ya})/2'),
      0x14: ('{m} = MRF - {xm} * {ym} (SSFR)', '{a} = {xa} + {ya}'), 0x15: ('{m} = MRF - {xm} * {ym} (SSFR)', '{a} = {xa} - {ya}'),
      0x16: ('{m} = MRF - {xm} * {ym} (SSFR)', '{a} = ({xa} + {ya})/2'),
      0x18: ('F{mn} = F{xmn} * F{ymn}', 'F{an} = F{xan} + F{yan}'), 0x19: ('F{mn} = F{xmn} * F{ymn}', 'F{an} = F{xan} - F{yan}'),
      0x1A: ('F{mn} = F{xmn} * F{ymn}', 'F{an} = FLOAT R{xan} BY R{yan}'),
      0x1B: ('F{mn} = F{xmn} * F{ymn}', 'R{an} = FIX F{xan} BY R{yan}'),
      0x1C: ('F{mn} = F{xmn} * F{ymn}', 'F{an} = (F{xan} + F{yan})/2'),
      0x1D: ('F{mn} = F{xmn} * F{ymn}', 'F{an} = ABS F{xan}'),
      0x1E: ('F{mn} = F{xmn} * F{ymn}', 'F{an} = MAX(F{xan}, F{yan})'),
      0x1F: ('F{mn} = F{xmn} * F{ymn}', 'F{an} = MIN(F{xan}, F{yan})')}
AI = {0: 'MR0F', 1: 'MR1F', 2: 'MR2F', 4: 'MR0B', 5: 'MR1B', 6: 'MR2B'}


def compute(c):
    """23-bit compute field -> text ('' for a NOP compute = all zero)."""
    if c == 0:
        return ''
    if not (c >> 22) & 1:
        cu, op, n, x, y = bits(c, 21, 20), bits(c, 19, 12), bits(c, 11, 8), bits(c, 7, 4), bits(c, 3, 0)
        if cu == 0:
            if op >> 4 == 0x7:
                return 'R%d = R%d + R%d, R%d = R%d - R%d' % (n, x, y, op & 15, x, y)
            if op >> 4 == 0xF:
                return 'F%d = F%d + F%d, F%d = F%d - F%d' % (n, x, y, op & 15, x, y)
            t = ALU_FIX.get(op)
            return t.format(n=n, x=x, y=y) if t else 'ALU?%02X n%d x%d y%d' % (op, n, x, y)
        if cu == 1:
            return mul(op, n, x, y)
        if cu == 2:
            t = SHIFT.get(op)
            return t.format(n=n, x=x, s='R%d' % y, f='R%d' % y) if t else 'SHIFT?%02X' % op
        return 'CU3?%06X' % c
    if bits(c, 21, 20) == 3 or bits(c, 21, 20) == 2:  # multiplier + dual add/subtract
        fl = bits(c, 21, 20) == 3
        s, m, a = bits(c, 19, 16), bits(c, 15, 12), bits(c, 11, 8)
        xm, ym, xa, ya = bits(c, 7, 6), 4 + bits(c, 5, 4), 8 + bits(c, 3, 2), 12 + bits(c, 1, 0)
        p = 'F' if fl else 'R'
        mm = '%s%d = %s%d * %s%d%s' % (p, m, p, xm, p, ym, '' if fl else ' (SSFR)')
        return '%s, %s%d = %s%d + %s%d, %s%d = %s%d - %s%d' % (mm, p, a, p, xa, p, ya, p, s, p, xa, p, ya)
    op = bits(c, 21, 16)
    if op >> 1 == 0:  # MR transfer
        ai, rk = bits(c, 15, 12), bits(c, 11, 8)
        r = AI.get(ai, 'AI?%d' % ai)
        return '%s = R%d' % (r, rk) if op & 1 else 'R%d = %s' % (rk, r)
    t = MF.get(op)
    if not t:
        return 'MF?%02X %06X' % (op, c)
    m, a = bits(c, 15, 12), bits(c, 11, 8)
    xmn, ymn, xan, yan = bits(c, 7, 6), 4 + bits(c, 5, 4), 8 + bits(c, 3, 2), 12 + bits(c, 1, 0)
    f = dict(m='R%d' % m, a='R%d' % a, xm='R%d' % xmn, ym='R%d' % ymn, xa='R%d' % xan, ya='R%d' % yan,
             mn=m, an=a, xmn=xmn, ymn=ymn, xan=xan, yan=yan)
    return t[0].format(**f) + ', ' + t[1].format(**f)


# ---------------------------------------------------------------- instruction (Appendix A)
def iff(cond):
    return '' if cond == 31 else 'IF %s ' % COND[cond]


def join(*parts):
    return ', '.join(p for p in parts if p)


def mem(g, i, m, post):
    """DM/PM access text; G=1 -> PM with DAG2 (I8-15/M8-15)."""
    sp, off = ('PM', 8) if g else ('DM', 0)
    a, b = 'I%d' % (i + off), m if isinstance(m, str) else 'M%d' % (m + off)
    return '%s(%s,%s)' % (sp, a, b) if post else '%s(%s,%s)' % (sp, b, a)


def xfer(memtxt, reg, write):
    return '%s = %s' % (memtxt, reg) if write else '%s = %s' % (reg, memtxt)


def target(addr):
    return '0x%05X' % (addr & 0xFFFFFF)


def dis(w, pc):
    top = bits(w, 47, 45)
    comp = compute(bits(w, 22, 0))
    if top == 1:  # type 1
        dm = xfer('DM(I%d,M%d)' % (bits(w, 43, 41), bits(w, 40, 38)), 'R%d' % bits(w, 36, 33), bits(w, 44, 44))
        pm = xfer('PM(I%d,M%d)' % (8 + bits(w, 32, 30), 8 + bits(w, 29, 27)), 'R%d' % bits(w, 26, 23), bits(w, 37, 37))
        return join(comp, dm, pm)
    if top == 2:  # type 3
        u, i, m, cond, g, d, ur = bits(w, 44, 44), bits(w, 43, 41), bits(w, 40, 38), bits(w, 37, 33), bits(w, 32, 32), bits(w, 31, 31), bits(w, 30, 23)
        return iff(cond) + join(comp, xfer(mem(g, i, m, u), ureg(ur), d))
    if top == 3:
        if not bits(w, 44, 44):  # type 4
            i, g, d, u, cond, data, dr = bits(w, 43, 41), bits(w, 40, 40), bits(w, 39, 39), bits(w, 38, 38), bits(w, 37, 33), sext(bits(w, 32, 27), 6), bits(w, 26, 23)
            return iff(cond) + join(comp, xfer(mem(g, i, str(data), u), 'R%d' % dr, d))
        src, cond, dst = bits(w, 43, 36), bits(w, 35, 31), bits(w, 30, 23)  # type 5
        return iff(cond) + join(comp, '%s = %s' % (ureg(dst), ureg(src)))
    if top == 4:
        if not bits(w, 44, 44):  # type 6 with data access
            i, m, cond, g, d, dr = bits(w, 43, 41), bits(w, 40, 38), bits(w, 37, 33), bits(w, 32, 32), bits(w, 31, 31), bits(w, 26, 23)
            return iff(cond) + join(shiftimm(w), xfer(mem(g, i, m, 1), 'R%d' % dr, d))
        i, m, g = bits(w, 43, 41), bits(w, 40, 38), bits(w, 37, 37)  # type 16
        return '%s = 0x%08X' % (mem(g, i, m, 1), bits(w, 31, 0))
    if top == 5:  # type 15
        g, i, d, ur, data = bits(w, 44, 44), bits(w, 43, 41), bits(w, 40, 40), bits(w, 39, 32), bits(w, 31, 0)
        return xfer(mem(g, i, '0x%X' % data, 0), ureg(ur), d)
    if top in (6, 7):  # type 10
        d, dmi, dmm, cond, dr = bits(w, 44, 44), bits(w, 43, 41), bits(w, 40, 38), bits(w, 37, 33), bits(w, 26, 23)
        jt = 'JUMP (M%d,I%d)' % (8 + bits(w, 29, 27), 8 + bits(w, 32, 30)) if top == 6 else \
            'JUMP %s' % target(pc + sext(bits(w, 32, 27), 6))
        return '%s%s, ELSE %s' % (iff(cond), jt, join(comp, xfer('DM(I%d,M%d)' % (dmi, dmm), 'R%d' % dr, d)))
    # top == 0
    op = bits(w, 44, 40)
    cond = bits(w, 37, 33)
    if op == 0:
        if not bits(w, 39, 39):
            return 'NOP'
        return 'IDLE16' if bits(w, 38, 37) == 1 else 'IDLE'
    if op == 1:
        return iff(cond) + (comp or 'NOP(compute)')
    if op == 2:
        return iff(cond) + shiftimm(w)
    if op == 4:
        return iff(cond) + join(comp, 'MODIFY %s' % mem(bits(w, 38, 38), bits(w, 32, 30), bits(w, 29, 27), 1)[2:])
    if op in (6, 7):
        b, a, j, ci = bits(w, 39, 39), bits(w, 38, 38), bits(w, 26, 26), bits(w, 24, 24)
        t = target(bits(w, 23, 0)) if op == 6 else target(pc + sext(bits(w, 23, 0), 24))
        return iff(cond) + '%s %s%s' % ('CALL' if b else 'JUMP', t, mods(j, 0 if b else a, 0 if b else ci))
    if op in (8, 9):
        b, a, j, e, ci = bits(w, 39, 39), bits(w, 38, 38), bits(w, 26, 26), bits(w, 25, 25), bits(w, 24, 24)
        t = '(M%d,I%d)' % (8 + bits(w, 29, 27), 8 + bits(w, 32, 30)) if op == 8 else target(pc + sext(bits(w, 32, 27), 6))
        s = iff(cond) + '%s %s%s' % ('CALL' if b else 'JUMP', t, mods(j, 0 if b else a, 0 if b else ci))
        return s + (', %s%s' % ('ELSE ' if e else '', comp) if comp else '')
    if op in (10, 11):
        j, e, lr = bits(w, 26, 26), bits(w, 25, 25), bits(w, 24, 24)
        m = [x for x, f in (('DB', j), ('LR', lr if op == 10 else 0)) if f]
        s = iff(cond) + ('RTS' if op == 10 else 'RTI') + (' (%s)' % ','.join(m) if m else '')
        return s + (', %s%s' % ('ELSE ' if e else '', comp) if comp else '')
    if op == 12:
        return 'LCNTR = 0x%X, DO %s UNTIL LCE' % (bits(w, 39, 24), target(pc + sext(bits(w, 23, 0), 24)))
    if op == 13:
        return 'LCNTR = %s, DO %s UNTIL LCE' % (ureg(bits(w, 39, 32)), target(pc + sext(bits(w, 23, 0), 24)))
    if op == 14:
        return 'DO %s UNTIL %s' % (target(pc + sext(bits(w, 23, 0), 24)), TERM[cond])
    if op == 15:
        return '%s = 0x%08X' % (ureg(bits(w, 39, 32)), bits(w, 31, 0))
    if op >> 2 == 4:  # type 14: 100GD
        g, d = bits(w, 41, 41), bits(w, 40, 40)
        return xfer('%s(0x%X)' % ('PM' if g else 'DM', bits(w, 31, 0)), ureg(bits(w, 39, 32)), d)
    if op == 20:
        bop = {0: 'SET', 1: 'CLR', 2: 'TGL', 4: 'TST', 5: 'XOR'}.get(bits(w, 39, 37), 'BOP?')
        return 'BIT %s %s 0x%08X' % (bop, ureg(0x70 | bits(w, 35, 32)), bits(w, 31, 0))
    if op == 22:
        g, i = bits(w, 38, 38), bits(w, 34, 32)
        return '%s (I%d, 0x%X)' % ('BITREV' if bits(w, 39, 39) else 'MODIFY', i + 8 * g, bits(w, 31, 0))
    if op == 23:
        names = ['PUSH LOOP', 'POP LOOP', 'PUSH STS', 'POP STS', 'PUSH PCSTK', 'POP PCSTK', 'FLUSH CACHE']
        return ', '.join(n for k, n in enumerate(names) if bits(w, 39 - k, 39 - k)) or 'T20?'
    if op == 24:
        t = target(pc + sext(bits(w, 23, 0), 24)) if bits(w, 38, 38) else target(bits(w, 23, 0))
        return 'CJUMP %s (DB)' % t
    if op == 25:
        return 'RFRAME'
    return '??? %012X' % w


def mods(j, a, ci):
    m = [x for x, f in (('DB', j), ('LA', a), ('CI', ci)) if f]
    return ' (%s)' % ','.join(m) if m else ''


def shiftimm(w):
    op, data, ex, n, x = bits(w, 21, 16), bits(w, 15, 8), bits(w, 30, 27), bits(w, 7, 4), bits(w, 3, 0)
    # SHIFTOP is 6 bits; Appendix B shifter opcodes are 8 bits with the low 2 bits always 0 in
    # Table B.6, so SHIFTOP = opcode >> 2 is the reading used here (not stated in the manual).
    t = SHIFT.get(op << 2)
    if not t:
        return 'SHIFTIMM?%02X' % op
    v = ex << 8 | data
    return t.format(n=n, x=x, s=str(sext(data, 8)), f='%d:%d' % (v & 63, v >> 6))


def load(image, base, count):
    h = struct.unpack_from('<%dH' % (count * 3), image, base)
    return {0x20000 + i: h[3 * i] | h[3 * i + 1] << 16 | h[3 * i + 2] << 32 for i in range(count)}


if __name__ == '__main__':
    a = sys.argv[1:]
    img = open(a[0], 'rb').read()
    pm = load(img, int(a[1], 16), int(a[2], 16))
    start = int(a[a.index('--start') + 1], 16) if '--start' in a else 0x20000
    n = int(a[a.index('--n') + 1], 0) if '--n' in a else len(pm)
    for pc in range(start, start + n):
        if pc in pm:
            print('%05X: %012X  %s' % (pc, pm[pc], dis(pm[pc], pc)))
