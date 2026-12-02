"""Replay a recorded copro input stream (M2_COPROLOG) through the recompiled copro test driver and through
the reference interpreter, and compare every output word and the DM state every <every> words.

usage: python tools/sharcreplay.py <driver.exe> <prog.bin> <base> <count> <entries> <log.txt> [--ext FILE] [--every N]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sharcsim  # noqa: E402
from sharcdis import load  # noqa: E402
from sharccrawl import crawl, table_entries  # noqa: E402


def main():
    a = sys.argv[1:]
    exe, img, base, count, n, log = a[0], a[1], int(a[2], 16), int(a[3], 16), int(a[4], 0), a[5]
    every = int(a[a.index('--every') + 1]) if '--every' in a else 1000
    extfile = a[a.index('--ext') + 1] if '--ext' in a else None
    ext = open(extfile, 'rb').read() if extfile else None
    words = [int(x, 16) for x in open(log).read().split()]
    stream = []
    for i, w in enumerate(words):
        stream.append(w)
        if (i + 1) % every == 0:
            stream.append('dump')
    stream.append('dump')
    pm = load(open(img, 'rb').read(), base, count)
    rc = sharcsim.run_c(exe, stream, extfile)
    rs = sharcsim.run_sim(pm, stream, ext)
    bad = 0
    for k, ((oc, dc), (os_, ds)) in enumerate(zip(rc, rs)):
        if oc != os_ or dc != ds:
            bad += 1
            if bad == 1:
                j = next((i for i in range(min(len(oc), len(os_))) if oc[i] != os_[i]), None)
                print('first difference in block %d (words %d-%d): outputs %d vs %d, first differing output %s, DM differs: %s'
                      % (k, k * every, (k + 1) * every - 1, len(oc), len(os_), j, dc != ds))
    print('%d words, %d blocks, %d outputs; blocks differing: %d' % (len(words), len(rc), sum(len(o) for o, _ in rc), bad))
    reach = crawl(pm, [0x20005] + table_entries(pm, 0x30000, n))
    print('coverage: %d of %d reachable words executed' % (len(reach & sharcsim.COVER), len(reach)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
