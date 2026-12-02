"""Reachable-code crawl of a host-booted SHARC program.

usage: python tools/sharccrawl.py <image> <base_hex> <count_hex> [extra entry hex ...] [--table DM_ADDR:N]
Seeds: 0x20005 (reset routine after the boot RTI, manual 11.6.3) and any extra entries. --table reads
N handler addresses that the program itself stores to DM with 'DM(I0,M0) = imm' after 'I0 = DM_ADDR'
(type 16 stores, as in the copro's command table set-up) and seeds them too.
Prints the reachable ranges, and every reachable word the disassembler could not decode.
"""
import sys
sys.path.insert(0, __file__.rsplit('\\', 1)[0].rsplit('/', 1)[0])
from sharcdis import load, dis, bits, sext


def flow(w, pc):
    """-> (successor list incl. fallthrough, ends_block). Delayed branches fall through 2 more words."""
    top = bits(w, 47, 45)
    succ, end = [], False
    if top in (6, 7):  # type 10: conditional jump, else falls through
        if top == 7:
            succ.append(pc + sext(bits(w, 32, 27), 6))
        return succ, False
    if top != 0:
        return succ, False
    op, cond = bits(w, 44, 40), bits(w, 37, 33)
    if op in (6, 7, 8, 9):
        b = bits(w, 39, 39)
        if op == 6:
            succ.append(bits(w, 23, 0))
        elif op == 7:
            succ.append((pc + sext(bits(w, 23, 0), 24)) & 0xFFFFFF)
        elif op == 9:
            succ.append(pc + sext(bits(w, 32, 27), 6))
        end = (cond == 31 and not b)
        if end and bits(w, 26, 26):
            succ += [pc + 1, pc + 2]  # delay slots
        return succ, end
    if op in (10, 11):  # RTS / RTI
        end = cond == 31
        if end and bits(w, 26, 26):
            succ += [pc + 1, pc + 2]
        return succ, end
    if op in (12, 13, 14):  # DO loops: body falls through; the loop end + 1 is reachable
        succ.append(((pc + sext(bits(w, 23, 0), 24)) & 0xFFFFFF) + 1)
        return succ, False
    if op in (24,):
        succ.append(bits(w, 23, 0) if not bits(w, 38, 38) else pc + sext(bits(w, 23, 0), 24))
        return succ + [pc + 1, pc + 2], True
    return succ, False


def table_entries(pm, dm_addr, n):
    out, i0 = [], None
    for pc in sorted(pm):
        w = pm[pc]
        if bits(w, 47, 40) == 0x0F and bits(w, 39, 32) == 0x10:  # I0 = imm
            i0 = bits(w, 31, 0)
            continue
        if i0 == dm_addr and bits(w, 47, 44) == 0x9 and bits(w, 43, 37) == 0:  # DM(I0,M0) = imm
            out.append(bits(w, 31, 0))
            if len(out) == n:
                return out
        elif i0 == dm_addr and bits(w, 47, 40) != 0x0F:  # other immediate loads (M0 = 1) are allowed
            break
    return out


def crawl(pm, seeds):
    seen, work = set(), list(seeds)
    while work:
        pc = work.pop()
        while pc in pm and pc not in seen:
            seen.add(pc)
            succ, end = flow(pm[pc], pc)
            work += [s for s in succ if s in pm]
            if end:
                break
            pc += 1
    return seen


def ranges(s):
    s = sorted(s)
    out, a = [], s[0]
    for x, y in zip(s, s[1:] + [None]):
        if y != x + 1:
            out.append((a, x))
            a = y
    return out


if __name__ == '__main__':
    args = [a for a in sys.argv[1:]]
    tbl = None
    if '--table' in args:
        i = args.index('--table')
        t = args[i + 1].split(':')
        tbl = (int(t[0], 16), int(t[1], 0))
        del args[i:i + 2]
    pm = load(open(args[0], 'rb').read(), int(args[1], 16), int(args[2], 16))
    seeds = [0x20005] + [int(x, 16) for x in args[3:]]
    if tbl:
        ents = table_entries(pm, *tbl)
        print('table %X: %d entries, %d distinct' % (tbl[0], len(ents), len(set(ents))))
        seeds += ents
    seen = crawl(pm, seeds)
    for a, b in ranges(seen):
        print('%05X-%05X (%d)' % (a, b, b - a + 1))
    print('reachable words:', len(seen), ' highest:', '%05X' % max(seen))
    bad = [pc for pc in sorted(seen) if '?' in dis(pm[pc], pc)]
    for pc in bad:
        print('UNDECODED %05X: %012X  %s' % (pc, pm[pc], dis(pm[pc], pc)))
