#!/bin/sh
# Re-run the boot test (with the sound board), feed every missing i960 and 68000 code address back to the
# recompilers, until a run ends cleanly.
# usage: ./discover_loop.sh <frames> [iterations]   (environment, e.g. M2_PRESS, is passed through)
cd "$(dirname "$0")"
F=${1:-3000}; N=${2:-20}
for i in $(seq 1 $N); do
  rm -f work/i960_extra_entries.txt work/m68k_extra_entries.txt
  M2_SOUND=1 timeout 900 work/gunblade_boot.exe roms/gunblade $F > work/boot_last.txt 2>&1
  if [ ! -s work/i960_extra_entries.txt ] && [ ! -s work/m68k_extra_entries.txt ]; then echo "clean after $i run(s)"; tail -3 work/boot_last.txt; exit 0; fi
  for k in i960 m68k; do
    if [ -s work/${k}_extra_entries.txt ]; then
      cat work/${k}_extra_entries.txt >> work/${k}_known_entries.txt
      sort -u work/${k}_known_entries.txt -o work/${k}_known_entries.txt
      echo "run $i: $k missing $(cat work/${k}_extra_entries.txt | tr '\n' ' ')"
    fi
  done
  ./build.sh > work/build_last.txt 2>&1 || { echo build failed; tail work/build_last.txt; exit 1; }
done
