/* Keyboard, mouse and Xbox pad -> Gunblade NY's inputs, laid out as MAME's gunblade ports (model2.cpp: model2 IN0,
 * rchase2 IN1, gunblade P1_X/P1_Y/P2_X/P2_Y on 315-5649 analog channels 0/2/1/3).
 *   5 / 6   coin 1 / 2          1 / 2   start 1 / 2
 *   F2      test                F1      service
 *   mouse   player 1 gun: position in the window, left button = trigger
 *   Xbox pad (first one connected): player 2 gun
 *           left stick moves the crosshair (a cursor), right trigger or A = trigger, Start = start 2, Back = coin 2
 * Gun position -> gun values: a straight line over MAME's PORT_MINMAX ranges (gun_set); not calibrated
 * against where the game puts its crosshair. */
#include <windows.h>
#include <stdint.h>
#include "input_win.h"
#include "../board/m2io.h"

typedef struct { WORD buttons; BYTE lt, rt; SHORT lx, ly, rx, ry; } XPad;
typedef struct { DWORD packet; XPad pad; } XState;
typedef DWORD (WINAPI *XInputGetStateFn)(DWORD, XState *);
static XInputGetStateFn xget;
enum { XB_START = 0x0010, XB_BACK = 0x0020, XB_A = 0x1000 };

void input_init(void)
{
    static const char *dlls[] = { "xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll" };
    for (int i = 0; i < 3 && !xget; i++) {
        HMODULE m = LoadLibraryA(dlls[i]);
        if (m) xget = (XInputGetStateFn)GetProcAddress(m, "XInputGetState");
    }
}

static int down(int vk) { return (GetAsyncKeyState(vk) & 0x8000) != 0; }
static float clamp01(float v) { return v < 0 ? 0 : v > 1 ? 1 : v; }

/* a gun pointed at (fx, fy) of the screen, 0..1 from the top left -> that player's analog channels */
static void gun_set(int player, float fx, float fy)
{
    fx = clamp01(fx); fy = clamp01(fy);
    if (player == 0) {
        m2_inputs.analog[0] = (uint8_t)(0x69 + fx * (0xff - 0x69) + 0.5f);   /* P1_X 0x69-0xFF */
        m2_inputs.analog[2] = (uint8_t)(0x11 + fy * (0xae - 0x11) + 0.5f);   /* P1_Y 0x11-0xAE */
    } else {
        m2_inputs.analog[1] = (uint8_t)(0x00 + fx * (0x96 - 0x00) + 0.5f);   /* P2_X 0x00-0x96 */
        m2_inputs.analog[3] = (uint8_t)(0x11 + fy * (0xae - 0x11) + 0.5f);   /* P2_Y 0x11-0xAE */
    }
}

/* stick deflection with the standard XInput dead zone, -1..1 */
static float stick(SHORT v)
{
    const float dz = 7849.0f;
    float f = (float)v;
    if (f > dz) return (f - dz) / (32767.0f - dz);
    if (f < -dz) return (f + dz) / (32768.0f - dz);
    return 0;
}

void input_update(HWND window)
{
    static float p2x = 0.5f, p2y = 0.5f;   /* player 2's crosshair, moved by the stick */
    static LARGE_INTEGER freq, last;
    LARGE_INTEGER now;
    if (!freq.QuadPart) { QueryPerformanceFrequency(&freq); QueryPerformanceCounter(&last); }
    QueryPerformanceCounter(&now);
    float dt = (float)(now.QuadPart - last.QuadPart) / (float)freq.QuadPart;
    last = now;
    if (dt > 0.1f) dt = 0.1f;

    uint8_t in0 = 0xff, in1 = 0xff;
    if (GetForegroundWindow() == window) {
        if (down('5')) in0 &= (uint8_t)~0x01;
        if (down('6')) in0 &= (uint8_t)~0x02;
        if (down(VK_F2)) in0 &= (uint8_t)~0x04;
        if (down(VK_F1)) in0 &= (uint8_t)~0x08;
        if (down('1')) in0 &= (uint8_t)~0x10;
        if (down('2')) in0 &= (uint8_t)~0x20;
        if (down(VK_LBUTTON)) in1 &= (uint8_t)~0x01;   /* P1 trigger */
        POINT p;
        RECT r;
        if (GetCursorPos(&p) && ScreenToClient(window, &p) && GetClientRect(window, &r) && r.right > 0 && r.bottom > 0)
            gun_set(0, (float)p.x / (float)r.right, (float)p.y / (float)r.bottom);
        XState st;
        if (xget) for (DWORD i = 0; i < 4; i++) {
            if (xget(i, &st) != 0) continue;   /* the first pad connected */
            const float speed = 1.0f;          /* full deflection crosses the screen in about a second */
            p2x = clamp01(p2x + stick(st.pad.lx) * speed * dt);
            p2y = clamp01(p2y - stick(st.pad.ly) * speed * dt);
            if (st.pad.rt > 64 || (st.pad.buttons & XB_A)) in1 &= (uint8_t)~0x02;   /* P2 trigger */
            if (st.pad.buttons & XB_START) in0 &= (uint8_t)~0x20;
            if (st.pad.buttons & XB_BACK) in0 &= (uint8_t)~0x02;
            break;
        }
        gun_set(1, p2x, p2y);
    }
    m2_inputs.in0 = in0;
    m2_inputs.in1 = in1;
}
