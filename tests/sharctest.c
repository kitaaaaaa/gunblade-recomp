/* Feeds hex words (one per line) to a recompiled SHARC program (RUN = its generated function); prints
   every output word, and for "dump" lines DM 0x30100-0x303FF. Same format as tests/coprotest.c, for
   tools/sharcsim.py --compare. Optional argument: external DM 0x1C00000 image (LE u32 words). */
#include "../src/copro/sharc_rt.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
void RUN(SH *c);
static SH c;
static uint32_t ext[0x200000];
static uint32_t buf[0x8000];   /* the board's buffer RAM as the copro sees it (zeros, as in tools/sharcsim.py) */
int main(int argc, char **argv)
{
    char ln[128];
    if (argc > 1) {
        FILE *f = fopen(argv[1], "rb");
        if (f) { c.ext_words = (uint32_t)fread(ext, 4, 0x200000, f); c.ext = ext; fclose(f); }
    }
    c.buf = buf;
    c.pc = 0x20005;
    RUN(&c);
    while (fgets(ln, sizeof ln, stdin)) {
        if (!strncmp(ln, "dump", 4)) {
            printf("dump");
            for (int i = 0x10100; i < 0x10400; i++) printf(" %08X", c.dm[i]);
            printf("\n");
            continue;
        }
        unsigned w;
        if (sscanf(ln, "%x", &w) != 1) continue;
        if (c.halted) continue;
        sh_push(&c, w);
        RUN(&c);
        while (sh_avail(&c)) printf("out %08X\n", sh_pop(&c));
    }
    return 0;
}
