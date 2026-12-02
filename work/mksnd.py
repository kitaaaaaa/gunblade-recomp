"""work/snd.bin for tools/m68krecomp.py: the sound program epr-18990.31 with its bytes swapped (as the Motor Raid
port's tools/build.py swapped()), padded to the 512 KB window."""
s = bytearray(open('roms/gunblade/epr-18990.31', 'rb').read())
s[0::2], s[1::2] = s[1::2], s[0::2]
open('work/snd.bin', 'wb').write(bytes(s) + bytes(0x80000 - len(s)))
