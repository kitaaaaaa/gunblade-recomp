/* Keyboard and mouse -> Gunblade NY's inputs, laid out as MAME's gunblade ports (model2.cpp: model2 IN0,
 * rchase2 IN1, gunblade P1_X/P1_Y/P2_X/P2_Y on 315-5649 analog channels 0/2/1/3).
 *   5 / 6   coin 1 / 2          1 / 2   start 1 / 2
 *   F2      test                F1      service
 *   mouse   player 1 gun: position in the window over MAME's ranges, left button = trigger
 * The mapping from window position to the gun values is a straight line over MAME's PORT_MINMAX ranges;
 * it has not been calibrated against where the game puts its crosshair. */
#include <windows.h>
#include <stdint.h>
#include "input_win.h"
#include "../board/m2io.h"

void input_init(void) {}

static int down(int vk) { return (GetAsyncKeyState(vk) & 0x8000) != 0; }

void input_update(HWND window)
{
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
        if (GetCursorPos(&p) && ScreenToClient(window, &p) && GetClientRect(window, &r) && r.right > 0 && r.bottom > 0) {
            float fx = (float)p.x / (float)r.right, fy = (float)p.y / (float)r.bottom;
            if (fx < 0) fx = 0; if (fx > 1) fx = 1;
            if (fy < 0) fy = 0; if (fy > 1) fy = 1;
            m2_inputs.analog[0] = (uint8_t)(0x69 + fx * (0xff - 0x69) + 0.5f);   /* P1_X 0x69-0xFF */
            m2_inputs.analog[2] = (uint8_t)(0x11 + fy * (0xae - 0x11) + 0.5f);   /* P1_Y 0x11-0xAE */
        }
    }
    m2_inputs.in0 = in0;
    m2_inputs.in1 = in1;
}
