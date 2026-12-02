#ifndef INPUT_WIN_H
#define INPUT_WIN_H
#include <windows.h>

void input_init(void);
void input_update(HWND window);   /* once per frame: keyboard and mouse -> m2_inputs */

#endif
