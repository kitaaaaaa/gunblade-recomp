/* Gunblade NY in a window: the recompiled game on the Model 2B board, drawn by the OpenGL renderer from the
 * Motor Raid port (src/video/m2video.c, itself from the Operation Moongate port's native Model 2 renderer).
 *
 * usage: gunblade.exe [romdir] [--scale N] [--no-gamma] [--shot FRAME file.bmp]
 *   --shot   save the window at that frame as a 24-bit BMP, then exit
 * Keys: see src/platform/input_win.c. Alt+Enter: fullscreen. Messages go to work/gunblade_log.txt. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "board/model2.h"
#include "board/m2io.h"
#include "video/glload.h"
#include "video/m2video.h"
#include "platform/input_win.h"
#include "snd/sndboard.h"

static HWND hwnd;
static HDC dc;
static LARGE_INTEGER freq, next_tick;
static double frame_ticks;
static uint64_t shot_frame;
static const char *shot_path;
static uint64_t shots_every; static const char *shots_dir;   /* --shots N dir: a BMP every N frames, keep running */
static FILE *rec;   /* M2_RECORD=<command>: every frame as raw bottom-up BGR24 piped to that command (e.g. ffmpeg) */
static void rec_close(void)
{
    extern void snd_close_wav(void);
    if (rec) { _pclose(rec); rec = NULL; }
    snd_close_wav();
}

static void save_shot(int w, int h, const char *path, int quit)
{
    int stride = (w * 3 + 3) & ~3;
    uint8_t *px = malloc((size_t)stride * h);
    glPixelStorei(GL_PACK_ALIGNMENT, 4);
    glReadBuffer(GL_BACK);
    glReadPixels(0, 0, w, h, 0x80E0 /* GL_BGR */, GL_UNSIGNED_BYTE, px);
    FILE *f = fopen(path, "wb");
    if (f) {
        uint32_t size = 54 + (uint32_t)(stride * h);
        uint8_t hd[54] = { 'B', 'M' };
        memcpy(hd + 2, &size, 4); hd[10] = 54; hd[14] = 40;
        memcpy(hd + 18, &w, 4); memcpy(hd + 22, &h, 4); hd[26] = 1; hd[28] = 24;
        fwrite(hd, 1, 54, f); fwrite(px, 1, (size_t)stride * h, f); fclose(f);
        printf("saved %s at frame %llu (%d polygons, %d windows)\n", path, (unsigned long long)m2.frame,
               m2.geo_frame.count, m2.geo_frame.windows);
        fflush(stdout);
    }
    free(px);
    if (quit) { rec_close(); ExitProcess(0); }
}

static void toggle_fullscreen(HWND h)   /* Alt+Enter: borderless fullscreen on the window's monitor, and back */
{
    static WINDOWPLACEMENT saved = { sizeof saved };
    LONG style = GetWindowLongA(h, GWL_STYLE);
    if (style & WS_OVERLAPPEDWINDOW) {
        MONITORINFO mi = { sizeof mi };
        if (!GetWindowPlacement(h, &saved) || !GetMonitorInfoA(MonitorFromWindow(h, MONITOR_DEFAULTTOPRIMARY), &mi)) return;
        SetWindowLongA(h, GWL_STYLE, (style & ~WS_OVERLAPPEDWINDOW) | WS_POPUP);
        SetWindowPos(h, HWND_TOP, mi.rcMonitor.left, mi.rcMonitor.top, mi.rcMonitor.right - mi.rcMonitor.left,
                     mi.rcMonitor.bottom - mi.rcMonitor.top, SWP_NOOWNERZORDER | SWP_FRAMECHANGED);
    } else {
        SetWindowLongA(h, GWL_STYLE, (style & ~WS_POPUP) | WS_OVERLAPPEDWINDOW);
        SetWindowPlacement(h, &saved);
        SetWindowPos(h, NULL, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOOWNERZORDER | SWP_FRAMECHANGED);
    }
}

static LRESULT CALLBACK wndproc(HWND h, UINT msg, WPARAM wp, LPARAM lp)
{
    if (msg == WM_CLOSE || msg == WM_DESTROY) ExitProcess(0);
    if (msg == WM_SYSKEYDOWN && wp == VK_RETURN && (lp & (1 << 29))) {
        if (!(lp & (1 << 30))) toggle_fullscreen(h);
        return 0;
    }
    if (msg == WM_SYSCHAR && wp == '\r') return 0;
    return DefWindowProcA(h, msg, wp, lp);
}

static void on_frame(void)
{
    MSG msg;
    while (PeekMessageA(&msg, NULL, 0, 0, PM_REMOVE)) { TranslateMessage(&msg); DispatchMessageA(&msg); }
    input_update(hwnd);
    { extern void script_inputs(void); script_inputs(); }   /* test runs: M2_SCRIPT (src/script.c) */
    { extern void autoplay_inputs(void); autoplay_inputs(); }   /* M2_AUTOPLAY (src/autoplay.c) */
    RECT r;
    GetClientRect(hwnd, &r);
    /* 3D screen offsets from the tile chip's sync registers (MAME horizontal_sync_w / vertical_sync_w),
       with the Motor Raid port's base values: crtc_x = 84 + H, crtc_y = 130 + V */
    int16_t hs = m2.stub[0x104] ? *(int16_t *)m2.stub[0x104] : 0, vs = m2.stub[0x106] ? *(int16_t *)m2.stub[0x106] : 0;
    M2Video in = { m2.tile_ram, m2.char_ram, (const uint16_t *)m2.pal_page, (const uint16_t *)m2.xlat_page,
                   &m2.geo_frame, (const uint32_t *)m2.texram0, (const uint32_t *)m2.texram1, m2.lumaram, 84 + hs, 130 + vs,
                   NULL, NULL, NULL, NULL, NULL, NULL };
    m2video_frame(&in, r.right - r.left, r.bottom - r.top);
    if (shot_path && m2.frame >= shot_frame) save_shot(r.right - r.left, r.bottom - r.top, shot_path, 1);
    static unsigned long long rec_from = (unsigned long long)-1;   /* M2_RECFROM=<frame>: first frame written */
    if (rec_from == (unsigned long long)-1) { const char *e = getenv("M2_RECFROM"); rec_from = e ? strtoull(e, NULL, 10) : 0; }
    if (rec && m2.frame >= rec_from) {
        static uint8_t *px; static int pw, ph;
        int w = r.right - r.left, h = r.bottom - r.top;
        if (w != pw || h != ph) { free(px); px = malloc((size_t)w * h * 3); pw = w; ph = h; }
        glPixelStorei(GL_PACK_ALIGNMENT, 1);
        glReadBuffer(GL_BACK);
        glReadPixels(0, 0, w, h, 0x80E0 /* GL_BGR */, GL_UNSIGNED_BYTE, px);
        fwrite(px, 1, (size_t)w * h * 3, rec);
    }
    if (shots_dir && m2.frame % shots_every == 0) { char fn[512]; snprintf(fn, sizeof fn, "%s/f%06llu.bmp", shots_dir, (unsigned long long)m2.frame); save_shot(r.right - r.left, r.bottom - r.top, fn, 0); }
    SwapBuffers(dc);
    LARGE_INTEGER now;   /* pace to the board's frame rate */
    QueryPerformanceCounter(&now);
    next_tick.QuadPart += (LONGLONG)frame_ticks;
    if (now.QuadPart > next_tick.QuadPart + (LONGLONG)(frame_ticks * 4)) next_tick = now;
    while (!shot_path && !shots_dir && !rec && now.QuadPart < next_tick.QuadPart) {
        LONGLONG left = (next_tick.QuadPart - now.QuadPart) * 1000 / freq.QuadPart;
        if (left > 2) Sleep((DWORD)(left - 1));
        QueryPerformanceCounter(&now);
    }
    if ((m2.frame % 300) == 0)
        fprintf(stderr, "frame %llu, %d polygons, %d windows\n", (unsigned long long)m2.frame, m2.geo_frame.count, m2.geo_frame.windows);
}

int main(int argc, char **argv)
{
    const char *roms = "roms/gunblade";
    int gamma = 1, scale = 2;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--no-gamma")) gamma = 0;
        else if (!strcmp(argv[i], "--scale") && i + 1 < argc) scale = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--shots") && i + 2 < argc) { shots_every = strtoull(argv[++i], NULL, 10); shots_dir = argv[++i]; if (!shots_every) shots_every = 1; }
        else if (!strcmp(argv[i], "--shot") && i + 2 < argc) { shot_frame = strtoull(argv[++i], NULL, 10); shot_path = argv[++i]; }
        else roms = argv[i];
    }
    if (scale < 1) scale = 1;
    CreateDirectoryA("work", NULL);
    if (!shot_path && !shots_dir) { freopen("work/gunblade_log.txt", "w", stderr); setvbuf(stderr, NULL, _IONBF, 0); }
    WNDCLASSA wc = { CS_OWNDC, wndproc, 0, 0, GetModuleHandleA(NULL), NULL, LoadCursor(NULL, IDC_CROSS), NULL, NULL, "gunblade" };
    RegisterClassA(&wc);
    RECT r = { 0, 0, 496 * scale, 384 * scale };
    AdjustWindowRect(&r, WS_OVERLAPPEDWINDOW, FALSE);
    hwnd = CreateWindowA("gunblade", "Gunblade NY", WS_OVERLAPPEDWINDOW | WS_VISIBLE, CW_USEDEFAULT, CW_USEDEFAULT,
                         r.right - r.left, r.bottom - r.top, NULL, NULL, wc.hInstance, NULL);
    HGLRC rc;
    if (!gl_create_context(hwnd, &dc, &rc)) return 1;
    gl_swap_interval(0);
    if (!m2video_init(gamma)) return 1;
    input_init();
    QueryPerformanceFrequency(&freq);
    QueryPerformanceCounter(&next_tick);
    frame_ticks = (double)freq.QuadPart * 656.0 * 424.0 / 16000000.0;
    CreateDirectoryA("nvram", NULL);
    m2_init(roms, "nvram/gunblade_eeprom.bin");
    { const char *rc = getenv("M2_RECORD"); if (rc) { rec = _popen(rc, "wb"); if (!rec) fprintf(stderr, "M2_RECORD: cannot start %s\n", rc); } }
    if (!snd_start(roms, !shot_path && !shots_dir && !rec)) fprintf(stderr, "sound board failed to start; running without sound\n");
    m2.on_frame = on_frame;
    i960_run(&m2.cpu);
    return 0;
}
