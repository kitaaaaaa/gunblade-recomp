/* Sega Model 2B-CRX board for the recompiled Gunblade NY: memory map, copro (SHARC, high-level), geometrizer
 * FIFO, interrupts, timers, vblank, link board, I/O board, sound UART. From the Power Sled port (J:\powersled),
 * itself adapted from the Motor Raid port's
 * Model 2A board (J:\Motoraid src/board/model2.c, HEAD d51b78e); the 2B differences follow MAME's
 * model2b_crx_mem (model2.cpp). Devices not written yet are RAM-backed stubs that count their accesses. */
#include <stdio.h>
#include <windows.h>
#include <stdlib.h>
#include <string.h>
#include "../cpu/i960.h"
#include "model2.h"
#include "m2io.h"
#include "../snd/sndboard.h"

#define CPU_HZ 25000000
#define FRAME_CYCLES (CPU_HZ / 16000000.0 * 656 * 424)   /* 16 MHz pixel clock, 656 x 424 (as Motor Raid) */

M2 m2;

/* ---------------- ROM loading (MAME ROM_START powsled / powsledr) ---------------- */
static uint8_t *load_file(const char *dir, const char *name, size_t want)
{
    char p[512];
    snprintf(p, sizeof p, "%s/%s", dir, name);
    FILE *f = fopen(p, "rb");
    if (!f) { fprintf(stderr, "missing ROM %s\n", p); exit(2); }
    uint8_t *b = malloc(want);
    size_t n = fread(b, 1, want, f);
    fclose(f);
    if (n != want) { fprintf(stderr, "ROM %s: %zu bytes, expected %zu\n", p, n, want); exit(2); }
    return b;
}

/* ROM_LOAD32_WORD pair: 16-bit halves interleaved into 32-bit words */
static void load32_word(uint8_t *dst, const char *dir, const char *even, const char *odd, size_t each)
{
    uint8_t *e = load_file(dir, even, each), *o = load_file(dir, odd, each);
    for (size_t i = 0; i < each; i += 2) {
        memcpy(dst + i * 2, e + i, 2);
        memcpy(dst + i * 2 + 2, o + i, 2);
    }
    free(e); free(o);
}

static void load_roms(const char *dir)   /* MAME ROM_START( gunblade ) */
{
    m2.prog = calloc(1, 0x200000);
    load32_word(m2.prog, dir, "epr-18988a.15", "epr-18989a.16", 0x80000);
    m2.data = calloc(1, 0x2000000);
    load32_word(m2.data + 0x000000, dir, "mpr-18974.11", "mpr-18975.12", 0x400000);
    load32_word(m2.data + 0x800000, dir, "mpr-18976.9", "mpr-18977.10", 0x400000);
    m2.copro_data = calloc(1, 0x800000);
    load32_word((uint8_t *)m2.copro_data, dir, "mpr-18986.29", "mpr-18987.30", 0x400000);
    m2.polygon_rom = calloc(1, 0x1000000);
    load32_word((uint8_t *)m2.polygon_rom + 0x000000, dir, "mpr-18980.17", "mpr-18981.21", 0x400000);
    load32_word((uint8_t *)m2.polygon_rom + 0x800000, dir, "mpr-18982.18", "mpr-18983.22", 0x400000);
    m2.texture_rom = calloc(1, 0x800000);
    load32_word((uint8_t *)m2.texture_rom, dir, "mpr-18985.27", "mpr-18984.25", 0x400000);
}

/* ---------------- memory map ---------------- */
static void map_direct(uint32_t lo, uint32_t size, uint8_t *mem, uint32_t memsize, int writable)
{
    for (uint32_t a = lo; a < lo + size; a += 0x10000) {
        uint8_t *p = mem + ((a - lo) % memsize);
        m2.cpu.rpage[a >> 16] = p;
        m2.cpu.wpage[a >> 16] = writable ? p : NULL;
    }
}

/* RAM-backed stub storage for unimplemented devices, one 64 KB page each, allocated on use */
static uint8_t *stub_page(uint32_t a)
{
    uint32_t pg = a >> 16;
    if (!m2.stub[pg]) m2.stub[pg] = calloc(1, 0x10000);
    return m2.stub[pg];
}

static void stub_count(uint32_t a, int write)
{
    uint32_t pg = a >> 16;
    if (write) m2.stub_writes[pg]++; else m2.stub_reads[pg]++;
}

/* ---------------- copro (SHARC): the recompiled program ----------------
 * MAME model2b: 0x884000 FIFO (program words while 0x980000 bit 31 is set), 0x880000 function port,
 * 0x8C0000 SHARC IOP registers, 0x980000 control, 0x980004 output-FIFO-empty, 0x980014 status.
 * The program itself is recompiled from the ROM (tools/sharcrecomp.py); the upload is only counted. */
void copro_gunblade_run(SH *c);
static void copro_run(void) { if (!m2.copro->halted) copro_gunblade_run(m2.copro); }

static uint32_t copro_fifo_read(void)
{
    if (!sh_avail(m2.copro)) {
        if (m2.copro_starve++ < 10)
            fprintf(stderr, "copro: i960 read an empty output FIFO (ip %08x, copro pc %05x%s)\n", m2.cpu.ip, m2.copro->pc,
                    m2.copro->halted ? ", halted" : "");
        return 0;
    }
    m2.copro_out++;
    return sh_pop(m2.copro);
}

static void copro_push_word(uint32_t v)
{
    {   /* DEBUG: M2_COPROLOG=<file>:<words>: write the first words sent to the copro (hex, one per line) */
        static FILE *lf; static long left = -1;
        if (left == -1) { const char *e = getenv("M2_COPROLOG"); left = 0;
            if (e) { char fn[512]; long n = 0; const char *k = strrchr(e, ':');
                if (k && k > e + 1) { snprintf(fn, sizeof fn, "%.*s", (int)(k - e), e); n = atol(k + 1); lf = fopen(fn, "w"); left = n; } } }
        if (lf && left > 0) { fprintf(lf, "%08X\n", v); if (--left == 0) fclose(lf); }
    }
    m2.copro_in++;
    sh_push(m2.copro, v);
    copro_run();
}

static void copro_ctl1_write(uint32_t v)
{
    if ((v ^ m2.coproctl) == 0x80000000u) {
        if (v & 0x80000000u) m2.coprocnt = 0;
        else {
            fprintf(stderr, "copro: boot after %u program words (recompiled copro)\n", m2.coprocnt);
            memset(m2.copro, 0, sizeof *m2.copro);
            m2.copro->ext = m2.copro_data;
            m2.copro->ext_words = 0x800000 / 4;
            m2.copro->buf = (uint32_t *)m2.bufferram;   /* 0x20000 bytes = 0x8000 words */
            m2.copro->pc = 0x20005;
            copro_run();
        }
    }
    m2.coproctl = v;
}

/* ---------------- interrupts / timers ---------------- */
static void irq_update(void)
{
    i960_set_irq_line(&m2.cpu, 0, (m2.intreq & 0x001) != 0);
    i960_set_irq_line(&m2.cpu, 1, (m2.intreq & 0x002) != 0);
    i960_set_irq_line(&m2.cpu, 2, (m2.intreq & 0x3fc) != 0);
    i960_set_irq_line(&m2.cpu, 3, (m2.intreq & 0xc00) != 0);
}

static uint32_t timer_read(int i)
{
    if (m2.timerrun[i]) {
        int64_t el = m2.cpu.cycles - m2.timerstart[i];
        m2.timervals[i] = m2.timerorig[i] - (uint32_t)el;
    }
    return m2.timervals[i];
}

static void timer_write(int i, uint32_t v)
{
    m2.timervals[i] = m2.timerorig[i] = v;
    m2.timerstart[i] = m2.cpu.cycles;
    m2.timerrun[i] = 1;
    m2.cpu.next_event = 0;
}

static void uart_pins(void);
static void comm_tick(void);
static int link_node;

void m2_scheduler(I960 *c)
{
    int64_t now = c->cycles, next = (int64_t)m2.next_vblank;
    uart_pins();
    {   /* the sound board's thread follows the main board's time (src/snd/sndboard.c) */
        extern volatile double snd_main_seconds, snd_seconds; extern int snd_headless, snd_started;
        snd_main_seconds = (double)c->cycles / CPU_HZ;
        /* headless test: keep both boards in lockstep so recordings line up with the game */
        if (snd_started && snd_headless) while (snd_seconds < snd_main_seconds - 0.03) Sleep(0);
    }
    for (int i = 0; i < 4; i++) {
        if (!m2.timerrun[i]) continue;
        int64_t due = m2.timerstart[i] + (int64_t)m2.timerorig[i];
        if (now >= due) {
            m2.timerrun[i] = 0;
            m2.timervals[i] = 0xfffff;
            uint32_t line = 1u << (i + 2);
            if (m2.intena & line) { m2.intreq |= line; irq_update(); }
        } else if (due < next) next = due;
    }
    if (now >= (int64_t)m2.next_vblank) {
        m2.frame++;
        m2.next_vblank += FRAME_CYCLES;
        /* 60 Hz mode or even frame: the geometrizer starts a new frame (MAME screen_vblank -> geo_parse) */
        if ((m2.videocontrol & 1) == 0 || (m2.frame & 1) == 0) {
            M2GeoSources src = { (const uint32_t *)m2.bufferram, m2.geo_read_start, m2.polygon_rom, 0x1000000 / 4 - 1,
                                 m2.texture_rom, 0x800000 / 2 - 1, m2.xlat_page[0xc000] };
            m2geo_parse(&src, &m2.geo_frame);
            m2.geo_frames++;
        }
        if (m2.intena & 1) { m2.intreq |= 1; irq_update(); }
        if (link_node >= 0) comm_tick();   /* MAME: m_m2comm->check_vint_irq() after the vblank interrupt */
        if (m2.on_frame) m2.on_frame();
        next = (int64_t)m2.next_vblank;
        for (int i = 0; i < 4; i++)
            if (m2.timerrun[i] && m2.timerstart[i] + (int64_t)m2.timerorig[i] < next)
                next = m2.timerstart[i] + (int64_t)m2.timerorig[i];
    }
    c->next_event = next;
}

/* ---------------- link board (M2COMM), as MAME without its network simulation ----------------
 * 0x1a00000-0x1a03fff shared RAM, 0x1a04000 CN (enable), 0x1a04002 FG (flag); mirror 0x10000.
 * (MAME sets Power Sled's frame offset to 0x180; that only matters for its network simulation.) */
static uint8_t comm_shared[0x4000];
static uint8_t comm_cn, comm_fg, comm_zfg;

/* Two boards linked (M2_LINK=<name>:<0|1>, one process per board). The link board's firmware is modelled as MAME's
 * M2COMM_SIMULATION (ref/mame/m2comm.cpp: cn_w, comm_tick at vblank, read_fg on FG reads, frame sync on), with its
 * TCP sockets replaced by two one-way message queues in a shared memory block "Local\m2link_<name>". A board's
 * "sockets" count as connected once the other board has enabled its link board (MAME opens them in comm_tick). */
#define LINK_MSG 0x1000          /* bytes per queued frame (MAME dataSize = frameSize + 1 = 0xE01 for frameSize 0xE00) */
#define LINK_SLOTS 256
typedef struct { volatile LONG head, tail; uint8_t msg[LINK_SLOTS][LINK_MSG]; } LinkQueue;
typedef struct { volatile LONG listening[2]; LinkQueue q[2]; } LinkShm;   /* q[n] = messages to board n */
static LinkShm *link_shm;
static int link_node = -1;       /* -1: no link (empty slot / passive model); set by link_init */
static int link_enable, link_id, link_alive, link_count, link_timer, link_zfg_delay;
static const int link_framesync = 1, link_frameoffset = 0x1c0;
static uint8_t link_buf[LINK_MSG];
static int link_log;   /* DEBUG: M2_LINKLOG=1 prints the control messages and state changes */

int m2_link_on(void) { return link_node >= 0; }

static void link_init(void)
{
    const char *e = getenv("M2_LINK");
    if (!e) return;
    const char *colon = strrchr(e, ':');
    if (!colon) { fprintf(stderr, "M2_LINK=<name>:<0|1>\n"); exit(2); }
    char name[200];
    snprintf(name, sizeof name, "Local\\m2link_%.*s", (int)(colon - e), e);
    link_node = atoi(colon + 1) & 1;
    link_log = getenv("M2_LINKLOG") != NULL;
    HANDLE h = CreateFileMappingA(INVALID_HANDLE_VALUE, NULL, PAGE_READWRITE, 0, sizeof(LinkShm), name);
    if (!h) { fprintf(stderr, "M2_LINK: CreateFileMapping failed\n"); exit(2); }
    link_shm = MapViewOfFile(h, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(LinkShm));
    if (!link_shm) { fprintf(stderr, "M2_LINK: MapViewOfFile failed\n"); exit(2); }
    link_shm->listening[link_node] = 0;
    link_shm->q[link_node].head = link_shm->q[link_node].tail = 0;
    fprintf(stderr, "link: board %d on %s\n", link_node, name);
}

static int link_connected(void) { return link_shm->listening[link_node] && link_shm->listening[link_node ^ 1]; }

static int read_frame(int dataSize)   /* MAME read_frame: one whole message, or 0 */
{
    LinkQueue *q = &link_shm->q[link_node];
    if (q->tail == q->head) return 0;
    memcpy(link_buf, q->msg[q->tail % LINK_SLOTS], (size_t)dataSize);
    MemoryBarrier();
    q->tail++;
    if (link_log && link_buf[0] >= 0xfc) fprintf(stderr, "link: frame %llu recv %02x %02x %02x\n", (unsigned long long)m2.frame, link_buf[0], link_buf[1], link_buf[2]);
    return dataSize;
}

static void send_frame(int dataSize)  /* MAME send_frame; a full queue waits for the other board to read */
{
    if (link_log && link_buf[0] >= 0xfc) fprintf(stderr, "link: frame %llu send %02x %02x %02x (connected %d)\n", (unsigned long long)m2.frame, link_buf[0], link_buf[1], link_buf[2], link_connected());
    if (!link_connected()) return;
    LinkQueue *q = &link_shm->q[link_node ^ 1];
    while (q->head - q->tail >= LINK_SLOTS) Sleep(1);
    memcpy(q->msg[q->head % LINK_SLOTS], link_buf, (size_t)dataSize);
    MemoryBarrier();
    q->head++;
}

static void send_data(int frameType, int frameStart, int frameSize, int dataSize)
{
    link_buf[0] = (uint8_t)frameType;
    for (int i = 0; i < frameSize; i++) link_buf[1 + i] = comm_shared[frameStart + i];
    send_frame(dataSize);
}

static void link_frame_size(int *frameStart, int *frameSize, int *frameOffset, int *dataSize)
{
    *frameStart = 0x2000;
    *frameSize = comm_shared[0x13] << 8 | comm_shared[0x12];
    *frameOffset = *frameStart | comm_shared[0x15] << 8 | comm_shared[0x14];
    *dataSize = *frameSize + 1;
    if (*dataSize > LINK_MSG || *frameOffset + *frameSize > 0x4000) { fprintf(stderr, "link: frame size %x offset %x out of range\n", *frameSize, *frameOffset); exit(2); }
}

/* MAME's receive loop while the link is up (shared by comm_tick and read_fg). With frame sync, a board that is not
 * the master waits here for the master's vsync message; if nothing arrives for 5 s the link counts as lost
 * (MAME: the rx socket closed -> linkalive 2). */
static void link_receive(int isMaster, int isSlave, int isRelay)
{
    int frameStart, frameSize, frameOffset, dataSize;
    link_frame_size(&frameStart, &frameSize, &frameOffset, &dataSize);
    DWORD t0 = GetTickCount();
    do {
        int recv = read_frame(dataSize);
        while (recv > 0) {
            int idx = link_buf[0];
            if (idx <= link_count) {
                for (int j = 0; j < frameSize; j++) comm_shared[frameOffset + j] = link_buf[1 + j];
                comm_zfg ^= 1;
                if (isSlave) send_data(link_id, frameStart, frameSize, dataSize);
                else if (isRelay) send_frame(dataSize);
            } else if (idx == 0xfc) {
                link_timer = 0;
                if (!isMaster) send_frame(dataSize);
            }
            recv = read_frame(dataSize);
        }
        if (link_timer == 1) {
            if (GetTickCount() - t0 > 5000) { fprintf(stderr, "link: rx connection lost\n"); link_alive = 2; link_timer = 0; break; }
            Sleep(0);
        }
    } while (link_timer == 1);
}

static void comm_tick(void)   /* MAME m2comm_device::comm_tick, called at vblank */
{
    if (!link_enable) return;
    int frameStart, frameSize, frameOffset, dataSize;
    link_frame_size(&frameStart, &frameSize, &frameOffset, &dataSize);
    int isMaster = (comm_fg == 1 || comm_shared[1] == 1);
    int isSlave = (comm_fg == 0 && comm_shared[1] == 2);
    int isRelay = (comm_fg == 0 && comm_shared[1] == 0);
    if (link_alive == 2) { comm_shared[0] = 0xff; return; }
    if (link_log && link_alive == 0 && m2.frame % 60 == 0)
        fprintf(stderr, "link: frame %llu waiting: connected %d master %d slave %d role %02x timer %d\n", (unsigned long long)m2.frame, link_connected(), isMaster, isSlave, comm_shared[1], link_timer);
    if (link_alive == 0) {
        comm_shared[0] = 0; comm_shared[2] = 0xff; comm_shared[3] = 0xff;
        link_shm->listening[link_node] = 1;          /* MAME: open the rx socket / connect the tx socket */
        if (link_connected()) {
            comm_zfg ^= 1;
            if (link_log && m2.frame < 372) fprintf(stderr, "link: frame %llu tick zfg -> %d\n", (unsigned long long)m2.frame, comm_zfg);
            int recv = read_frame(dataSize);
            while (recv > 0) {
                int idx = link_buf[0];
                if (idx == 0xff) {
                    if (isMaster) { link_id = 1; link_count = link_buf[1]; link_timer = 0; }
                    else { if (isSlave) link_buf[1]++; send_frame(dataSize); }
                } else if (idx == 0xfe) {
                    if (isSlave) { link_id = link_buf[1]; link_count = link_buf[2]; link_buf[1]--; send_frame(dataSize); }
                    else if (isRelay) { link_id = 0; link_count = link_buf[2]; send_frame(dataSize); }
                    fprintf(stderr, "link: established - id %02x of %02x (frame %llu)\n", link_id, link_count, (unsigned long long)m2.frame);
                    link_alive = 1;
                    comm_shared[0] = 1; comm_shared[2] = (uint8_t)link_id; comm_shared[3] = (uint8_t)link_count;
                }
                recv = link_alive == 0 ? read_frame(dataSize) : 0;
            }
            if (isMaster && link_alive == 0) {
                if (link_timer == 1) { link_buf[0] = 0xff; link_buf[1] = 1; link_buf[2] = 0; send_frame(dataSize); }
                else if (link_timer == 0) {
                    link_buf[0] = 0xfe; link_buf[1] = (uint8_t)link_count; link_buf[2] = (uint8_t)link_count; send_frame(dataSize);
                    fprintf(stderr, "link: established - id %02x of %02x (frame %llu)\n", link_id, link_count, (unsigned long long)m2.frame);
                    link_alive = 1;
                    comm_shared[0] = 1; comm_shared[2] = (uint8_t)link_id; comm_shared[3] = (uint8_t)link_count;
                } else link_timer--;
            }
        }
    }
    if (link_alive == 1) {
        link_receive(isMaster, isSlave, isRelay);
        link_timer = link_framesync;
        if (isMaster) {
            send_data(link_id, frameStart, frameSize, dataSize);
            link_buf[0] = 0xfc; link_buf[1] = 1; send_frame(dataSize);
        }
        link_zfg_delay = 2;
    }
}

static void read_fg(void)     /* MAME m2comm_device::read_fg */
{
    if (link_zfg_delay > 0) { link_zfg_delay--; return; }
    if (link_alive == 1)
        link_receive(comm_fg == 1 || comm_shared[1] == 1, comm_fg == 0 && comm_shared[1] == 2, comm_fg == 0 && comm_shared[1] == 0);
}

static void cn_write(uint8_t v)  /* MAME cn_w (simulation) */
{
    comm_cn = v & 1;
    if (link_node < 0) { if (!comm_cn) comm_zfg = comm_cn = comm_fg = 0; return; }
    if (!comm_cn) { link_enable = 0; comm_zfg = comm_cn = comm_fg = 0; return; }
    link_enable = 1; link_id = 0; link_alive = 0; link_count = 0; link_timer = 0xe8;
    if (link_log) fprintf(stderr, "link: frame %llu CN=1\n", (unsigned long long)m2.frame);
    memset(comm_shared, 0, sizeof comm_shared);
    comm_shared[0x01] = 0x02;
    comm_shared[0x12] = 0x00; comm_shared[0x13] = 0x0e;
    comm_shared[0x14] = link_frameoffset & 0xff; comm_shared[0x15] = link_frameoffset >> 8;
    comm_tick();
}

static void comm_byte_read(uint32_t a, uint8_t *v)
{
    uint32_t o = a & 0xffff;
    if (o < 0x4000) *v = comm_shared[o];
    else if (o == 0x4000) *v = (uint8_t)(comm_cn | 0xfe);
    else if (o == 0x4002) {
        if (link_node >= 0) read_fg();
        *v = (uint8_t)(comm_fg | (uint8_t)(~comm_zfg << 7) | 0x7e);
        static unsigned n;
        if (link_log && (++n <= 40 || (n & (n - 1)) == 0 || (m2.frame >= 360 && m2.frame < 380))) fprintf(stderr, "link: frame %llu FG read #%u = %02x\n", (unsigned long long)m2.frame, n, *v);
    }
    else *v = 0;
}

static void comm_byte_write(uint32_t a, uint8_t v)
{
    uint32_t o = a & 0xffff;
    if (o < 0x4000) comm_shared[o] = v;
    else if (o == 0x4000) cn_write(v);
    else if (o == 0x4002) comm_fg = v & 1;
}

/* ---------------- geometrizer FIFO (MAME geo_w / geo_prg_w / geo_ctl1_w) ----------------
 * On 2B the geometrizer is a SHARC as well; its program upload (0x804000 while 0x980008 bit 31 is set,
 * IOP at 0x840000) is counted and ignored, as in MAME, and its command list is parsed by src/video/m2geo.c. */
uint32_t geo_chain[0x8000][4];   /* capture: return addresses of the routines that wrote each list word */
static void push_geo(uint32_t v)
{
    uint32_t *ch = geo_chain[(m2.geo_write_start / 4) & 0x7fff], fp = m2.cpu.r[0] & ~0x3fu;
    for (int i = 0; i < 4; i++) { ch[i] = fp ? rd32(&m2.cpu, fp + 8) : 0; fp = fp ? rd32(&m2.cpu, fp) & ~0x3fu : 0; }
    ((uint32_t *)m2.bufferram)[(m2.geo_write_start / 4) & 0x7fff] = v;
    m2.geo_write_start += 4;
}

static void geo_reg_write(uint32_t address, uint32_t data)
{
    if (address < 0x1000) {
        if (data & 0x80000000u) {
            push_geo((data & 0x800fffffu) | (((address >> 4) & 0x3f) << 23));
        } else if ((address & 0xf) == 0) {
            uint32_t r = (data & 0x000fffffu) | (((address >> 4) & 0x3f) << 23);
            if (((address >> 4) & 0xc0) && ((address >> 4) & 0x3f) == 1)
                r |= ((address >> 10) & 3) << 29;   /* eye mode */
            push_geo(r);
        }
    } else if (address == 0x1008) m2.geo_write_start = data & 0xfffff;
    else if (address == 0x3008) m2.geo_read_start = data & 0xfffff;
    else if (m2.geo_badreg++ < 10) fprintf(stderr, "geo: write %08x = %08x\n", 0x800000 + address, data);
}

/* ---------------- sound UART (i8251) at 0x9C0000 (2B: data at +0, status/command at +4, byte lane 0) --------
 * The other side is the sound board (src/snd/sndboard.c); the transmitter is timed on the main board's clock. */
static struct { int next_mode; uint8_t mode, cmd, rx_data; int rx_full, txrdy_pin, rxrdy_pin;
                int hold_full; uint8_t hold; int64_t shift_until; } U = { 1 };
#define UART_CHAR_CYCLES (CPU_HZ * 10 / 31250)
uint32_t uart_busy_reads, uart_bytes_sent;

static void uart_tx_step(void)
{
    int64_t now = m2.cpu.cycles;
    if (U.hold_full && now >= U.shift_until) {
        {   /* DEBUG: M2_SNDLOG=<file>: every byte to the sound board with its frame */
            static FILE *sl; static int sc;
            if (!sc) { sc = 1; const char *e = getenv("M2_SNDLOG"); if (e) sl = fopen(e, "w"); }
            if (sl) { fprintf(sl, "%llu %02x\n", (unsigned long long)m2.frame, U.hold); fflush(sl); }
        }
        {   /* DEBUG: M2_SNDONLY=<frame>: from that frame, only music packets (ae 10 nn) reach the sound board.
               The game sends 3-byte packets "ae cmd arg"; cmd 0x10 = music track (measured: area tracks at area starts) */
            static long long only = -2; static uint8_t pk[3]; static int pn;
            if (only == -2) { const char *e = getenv("M2_SNDONLY"); only = e ? strtoll(e, NULL, 10) : -1; }
            if (only >= 0 && (long long)m2.frame >= only) {
                if (U.hold == 0xae) pn = 0;
                if (pn < 3) pk[pn++] = U.hold;
                if (pn == 3) { if (pk[1] == 0x10) { snd_send_byte(pk[0]); snd_send_byte(pk[1]); snd_send_byte(pk[2]); } pn = 4; }
            } else snd_send_byte(U.hold);
        }
        U.hold_full = 0;
        U.shift_until = (U.shift_until > now ? U.shift_until : now) + UART_CHAR_CYCLES;
    }
}
static void uart_fetch(void)
{
    if (!U.rx_full) { int b = snd_recv_byte(); if (b >= 0) { U.rx_data = (uint8_t)b; U.rx_full = 1; } }
}
static int uart_txrdy(void) { uart_tx_step(); return !U.hold_full; }
static uint8_t uart_status(void)
{
    uart_fetch();
    int txr = uart_txrdy();
    return (uint8_t)((txr ? 1 : 0) | (U.rx_full ? 2 : 0) | ((txr && m2.cpu.cycles >= U.shift_until) ? 4 : 0));
}
static void uart_pins(void)   /* MAME sound_ready_w: on a change of TxRDY / RxRDY, raise irq bit 10 if one is set */
{
    uart_fetch();
    int tx = (U.cmd & 1) && uart_txrdy(), rx = (U.cmd & 4) && U.rx_full;
    if (tx != U.txrdy_pin || rx != U.rxrdy_pin) {
        U.txrdy_pin = tx; U.rxrdy_pin = rx;
        if ((tx || rx) && (m2.intena & 0x400)) { m2.intreq |= 0x400; irq_update(); }
    }
}
static uint8_t uart_read(int reg)
{
    if (reg) { uint8_t st = uart_status(); if (!(st & 1)) uart_busy_reads++; return st; }
    uart_fetch();
    uint8_t v = U.rx_data;
    U.rx_full = 0;
    uart_pins();
    return v;
}
static void uart_write(int reg, uint8_t v)
{
    if (!reg) { uart_tx_step(); U.hold = v; U.hold_full = 1; uart_bytes_sent++; uart_tx_step(); uart_pins(); return; }
    if (U.next_mode) { U.mode = v; U.next_mode = 0; return; }
    if (v & 0x40) { U.next_mode = 1; v = 0x40; }
    U.cmd = v;
    uart_pins();
}

/* ---------------- MMIO ---------------- */
int m2_mmio_burst(I960 *c, uint32_t a)
{
    (void)c;
    /* MAME's BURST flag: device ranges that step; registers and FIFOs see one address */
    return a >= 0x11400000 && a < 0x11410000;
}

uint32_t m2_mmio_read(I960 *c, uint32_t a, int size)
{
    (void)c;
    if (a >= 0x884000 && a < 0x888000) return copro_fifo_read();
    if (a >= 0x804000 && a < 0x808000) return 0xffffffffu;   /* MAME geo_prg_r */
    if (a >= 0x10000000 && a < 0x10200000)   /* MAME render_mode_r */
        return (((m2.render_mode >> 14) & 1) << 14) | (((m2.render_mode >> 2) & 1) << 2) | (m2.render_mode & 1);
    if (a >= 0x800000 && a < 0x804000) {
        uint32_t ad = a - 0x800000;
        return ad == 0x2008 ? m2.geo_write_start : ad == 0x3008 ? m2.geo_read_start : 0;
    }
    if (a >= 0x11400000 && a < 0x11410000) {   /* luma RAM, umask16 0x00ff: one byte per 16-bit unit */
        uint32_t v = 0;
        for (int i = 0; i < size; i++) { uint32_t b = a + (uint32_t)i; if (!(b & 1)) v |= (uint32_t)m2.lumaram[((b - 0x11400000) >> 1) & 0x7fff] << (8 * i); }
        return v;
    }
    switch (a) {
    case 0x980000: return m2.coproctl;
    case 0x980004: return sh_avail(m2.copro) ? 0 : 1;               /* MAME fifo_control_r */
    case 0x980014: return m2.coprocnt == 0 ? 0xffffffffu : 0;       /* MAME copro_status_r */
    case 0x98000c: {   /* MAME videoctl_r */
        uint32_t fn = (m2.render_mode & 4) ? (((uint32_t)m2.frame & 1) << 2) : (((uint32_t)m2.frame & 2) << 1);
        return fn | (m2.videocontrol & 3);
    }
    case 0xe80000: return m2.intreq;
    case 0xe80004: return m2.intena;
    case 0xf00000: case 0xf00004: case 0xf00008: case 0xf0000c: return timer_read((a >> 2) & 3);
    }
    if (a >= 0x9c0000 && a < 0x9c0008) return (a & 3) ? 0 : uart_read((int)((a >> 2) & 1));
    /* MAME model2b_crx_mem maps only 0x1C00000-0x1C0001F (I/O board) and 0x1C00040 (write-only) here: the rest is
       unmapped and reads 0. Virtual-On writes 0x4D to 0x1C00202 and reads it back to tell which I/O board is fitted
       (0x2730): an echo would make it skip the 315-5649 inputs (docs/tps-mod-notes.md). */
    if (a >= 0x1c00020 && a < 0x1c10000) return 0;
    if (a >= 0x1c00000 && a < 0x1c00020) {   /* 315-5649: register n at byte (n/2)*4 + (n&1)*2 */
        uint32_t v = 0;
        for (int i = 0; i < size; i++) {
            uint32_t b = a + (uint32_t)i, lane = b & 3;
            if (lane == 0 || lane == 2) v |= (uint32_t)m2io_read((int)(((b - 0x1c00000) >> 2) * 2 + (lane >> 1))) << (8 * i);
        }
        return v;
    }
    if ((a & ~0x1ffffu) == 0x1a00000) {
        uint32_t v = 0;
        for (int i = 0; i < size; i++) { uint8_t b; comm_byte_read(a + (uint32_t)i, &b); v |= (uint32_t)b << (8 * i); }
        m2.comm_reads++;
        return v;
    }
    stub_count(a, 0);
    uint8_t *p = stub_page(a);
    uint32_t v = 0;
    memcpy(&v, p + (a & 0xffff), (size_t)size);
    return v;
}

void m2_mmio_write(I960 *c, uint32_t a, uint32_t v, int size)
{
    (void)c;
    if (a >= 0x884000 && a < 0x888000) {
        if (m2.coproctl & 0x80000000u) m2.coprocnt++;   /* SHARC program upload: the HLE needs no program */
        else copro_push_word(v);
        return;
    }
    if (a >= 0x880000 && a < 0x884000) {   /* copro function port */
        copro_push_word((v & 0x800fffffu) | ((((a - 0x880000) >> 4) & 0xff) << 23));
        return;
    }
    if (a >= 0x8c0000 && a < 0x8c1000) { m2.copro_iop_writes++; return; }   /* copro SHARC IOP (DMA set-up for the upload) */
    if (a >= 0x840000 && a < 0x841000) { m2.geo_iop_writes++; return; }     /* geometrizer SHARC IOP: unmapped in MAME */
    if (a >= 0x10000000 && a < 0x10200000) { m2.render_mode = v & 0x4005; return; }
    if (a >= 0x800000 && a < 0x804000) { geo_reg_write(a - 0x800000, v); return; }
    if (a >= 0x804000 && a < 0x808000) { if (m2.geoctl & 0x80000000u) m2.geocnt++; else push_geo(v); return; }
    if (a >= 0x11400000 && a < 0x11410000) {
        for (int i = 0; i < size; i++) { uint32_t b = a + (uint32_t)i; if (!(b & 1)) m2.lumaram[((b - 0x11400000) >> 1) & 0x7fff] = (uint8_t)(v >> (8 * i)); }
        return;
    }
    switch (a) {
    case 0x980000: copro_ctl1_write(v); return;
    case 0x980020: return;   /* MAME: bank control, set to 0 during the SHARC upload */
    case 0x98000c: m2.videocontrol = v; return;
    case 0x980008: if ((v ^ m2.geoctl) == 0x80000000u && (v & 0x80000000u)) m2.geocnt = 0; m2.geoctl = v; return;
    case 0xe80000: m2.intreq &= v; irq_update(); return;
    case 0xe80004: m2.intena = v; if ((v & 0x400) && (U.txrdy_pin || U.rxrdy_pin)) { m2.intreq |= 0x400; irq_update(); } return;
    case 0xf00000: case 0xf00004: case 0xf00008: case 0xf0000c: timer_write((a >> 2) & 3, v); return;
    }
    if (a < 0x200000) return;   /* ROM */
    if (a >= 0x9c0000 && a < 0x9c0008) { if (!(a & 3)) uart_write((int)((a >> 2) & 1), (uint8_t)v); return; }
    if (a >= 0x1c00020 && a < 0x1c10000) return;   /* unmapped (see m2_mmio_read) */
    if (a >= 0x1c00000 && a < 0x1c00020) {
        for (int i = 0; i < size; i++) {
            uint32_t b = a + (uint32_t)i, lane = b & 3;
            if (lane == 0 || lane == 2) m2io_write((int)(((b - 0x1c00000) >> 2) * 2 + (lane >> 1)), (uint8_t)(v >> (8 * i)));
        }
        return;
    }
    if ((a & ~0x1ffffu) == 0x1a00000) {
        for (int i = 0; i < size; i++) comm_byte_write(a + (uint32_t)i, (uint8_t)(v >> (8 * i)));
        m2.comm_writes++;
        return;
    }
    stub_count(a, 1);
    memcpy(stub_page(a) + (a & 0xffff), &v, (size_t)size);
}

/* ---------------- setup ---------------- */
void save_backup(void)
{
    const char *p = getenv("M2_BACKUP");
    FILE *f = p ? fopen(p, "wb") : NULL;
    if (f) { fwrite(m2.backup, 1, 0x10000, f); fclose(f); }
}

void m2_init(const char *romdir, const char *eeprom_path)
{
    m2io_init(eeprom_path);
    load_roms(romdir);
    m2.copro = calloc(1, sizeof *m2.copro);
    m2.ram200 = calloc(1, 0x40000);
    m2.workram = calloc(1, 0x100000);
    m2.bufferram = calloc(1, 0x20000);
    for (int i = 0; i < 0x20000 / 4; i++) ((uint32_t *)m2.bufferram)[i] = 0x07800f0f;
    /* each sheet is 1 MB (the texel fetch reaches word 0x3FFFF at most, MAME model2rd.ipp get_texel); 2 MB is
       allocated because the renderer uploads 0x200000 bytes per sheet, as for the Model 2A texture RAM */
    m2.texram0 = calloc(1, 0x200000);
    m2.texram1 = calloc(1, 0x200000);
    m2.lumaram = calloc(1, 0x8000);
    m2.backup = calloc(1, 0x10000);
    memset(m2.backup, 0xff, 0x10000);
    {   /* M2_BACKUP=<file>: backup SRAM (0x1D00000) loaded from the file if it exists and saved to it at exit */
        static const char *bpath;
        bpath = getenv("M2_BACKUP");
        if (bpath) {
            FILE *f = fopen(bpath, "rb");
            if (f) { size_t n = fread(m2.backup, 1, 0x10000, f); fclose(f); fprintf(stderr, "backup RAM: %zu bytes from %s\n", n, bpath); }
            void save_backup(void);
            atexit(save_backup);
        }
    }
    link_init();
    I960 *c = &m2.cpu;
    map_direct(0x000000, 0x200000, m2.prog, 0x200000, 0);
    map_direct(0x200000, 0x40000, m2.ram200, 0x40000, 1);
    map_direct(0x500000, 0x100000, m2.workram, 0x100000, 1);
    map_direct(0x900000, 0x80000, m2.bufferram, 0x20000, 1);
    map_direct(0x1d00000, 0x10000, m2.backup, 0x10000, 1);
    /* tilemap: tile RAM 0x1000000 mirror 0x110000, char RAM 0x1080000 mirror 0x100000 */
    m2.tile_ram = calloc(1, 0x10000);
    m2.char_ram = calloc(1, 0x80000);
    map_direct(0x1000000, 0x10000, m2.tile_ram, 0x10000, 1);
    map_direct(0x1010000, 0x10000, m2.tile_ram, 0x10000, 1);
    map_direct(0x1100000, 0x10000, m2.tile_ram, 0x10000, 1);
    map_direct(0x1110000, 0x10000, m2.tile_ram, 0x10000, 1);
    map_direct(0x1080000, 0x80000, m2.char_ram, 0x80000, 1);
    map_direct(0x1180000, 0x80000, m2.char_ram, 0x80000, 1);
    /* palette 0x1800000-0x1803fff, colorxlat 0x1810000-0x181bfff */
    m2.pal_page = calloc(1, 0x10000);
    m2.xlat_page = calloc(1, 0x10000);
    map_direct(0x1800000, 0x10000, m2.pal_page, 0x10000, 1);
    map_direct(0x1810000, 0x10000, m2.xlat_page, 0x10000, 1);
    map_direct(0x2000000, 0x2000000, m2.data, 0x2000000, 0);
    map_direct(0x6000000, 0x1000000, m2.data + 0x1000000, 0x1000000, 0);
    /* 2B texture RAM (MAME model2b_crx_mem): 0 at 0x11000000 and 0x11100000, 1 at 0x11200000 and 0x11300000 */
    map_direct(0x11000000, 0x200000, m2.texram0, 0x100000, 1);
    map_direct(0x11200000, 0x200000, m2.texram1, 0x100000, 1);
    m2.next_vblank = FRAME_CYCLES;
    c->host = &m2;
    i960_reset(c);
    c->next_event = 0;
}
