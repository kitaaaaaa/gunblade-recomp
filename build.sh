#!/bin/sh
# Gunblade NY boot test build: recompile the i960 and copro programs, then compile with the Virtual-On tools' clang.
set -e
cd "$(dirname "$0")"
rm -f work/gunblade_boot.exe work/gunblade.exe
CC="/j/A Certain Magical Virtual-On Decomp/tools/llvm/bin/clang.exe"
python work/mkcode.py
python tools/i960recomp.py work/code.bin work/gen/i960 work/i960_known_entries.txt
python work/mksnd.py
touch work/m68k_known_entries.txt
python tools/m68krecomp.py work/snd.bin work/gen/m68k work/m68k_known_entries.txt
python tools/sharcrecomp.py work/prog.bin 5b4f0 1b2e 30000:144 work/gen/copro_gunblade.c --name copro_gunblade_run
mkdir -p work/obj
SDL=tools/sdl3/SDL3-3.4.20
for f in work/gen/m68k/*.c; do
  INCLUDE= "$CC" -c -O1 -std=c11 -D_CRT_SECURE_NO_WARNINGS -Wno-unused-label -Wno-unused-variable -Isrc/snd -o "work/obj/snd_$(basename "$f" .c).o" "$f" &
done
for f in work/gen/i960/*.c; do
  INCLUDE= "$CC" -c -O1 -std=c11 -D_CRT_SECURE_NO_WARNINGS -Wno-unused-label -Wno-unused-variable -Isrc/cpu -o "work/obj/$(basename "$f" .c).o" "$f" &
done
# the copro C is one large function (slow to compile): only when it changed
if [ ! work/obj/copro_gunblade.o -nt work/gen/copro_gunblade.c ]; then
  INCLUDE= "$CC" -c -O1 -std=c11 -D_CRT_SECURE_NO_WARNINGS -Wno-unused-label -Isrc/copro -o work/obj/copro_gunblade.o work/gen/copro_gunblade.c &
fi
wait
for f in src/cpu/i960_rt.c src/board/model2.c src/board/m2io.c src/video/m2geo.c src/main.c src/script.c src/autoplay.c src/snd/m68k_rt.c src/snd/scsp.c src/snd/sndboard.c; do
  INCLUDE= "$CC" -c -O1 -g -std=c11 -D_CRT_SECURE_NO_WARNINGS -Wno-unused-function -I$SDL/include -Isrc -o "work/obj/$(basename "$f" .c).o" "$f"
done
INCLUDE= "$CC" -g -o work/gunblade_boot.exe $(ls work/obj/*.o | grep -v -e main_win -e m2video -e glload -e input_win) $SDL/lib/x64/SDL3.lib -lwinmm
echo built work/gunblade_boot.exe
# the windowed game
for f in src/video/m2video.c src/video/glload.c src/platform/input_win.c src/main_win.c; do
  INCLUDE= "$CC" -c -O1 -g -std=c11 -D_CRT_SECURE_NO_WARNINGS -Wno-unused-function -Isrc -o "work/obj/$(basename "$f" .c).o" "$f"
done
INCLUDE= "$CC" -g -o work/gunblade.exe $(ls work/obj/*.o | grep -v -e '/main\.o') -lopengl32 -lgdi32 -luser32 -lwinmm $SDL/lib/x64/SDL3.lib -Wl,/subsystem:windows -Wl,/entry:mainCRTStartup
echo built work/gunblade.exe
