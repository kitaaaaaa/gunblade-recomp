"""work/code.bin for the recompiler: the program ROM at 0 and the game's RAM copy of ROM 0x96D40..
(0x148 words, copied by 0x97160) at 0x532E50, where it runs."""
b = open('work/prog.bin', 'rb').read()
img = bytearray(0x540000)
img[0:len(b)] = b
img[0x532e50:0x532e50 + 0x148 * 4] = b[0x96d40:0x96d40 + 0x148 * 4]
open('work/code.bin', 'wb').write(img)
