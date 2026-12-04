"""Build Gunblade NY: import the ROMs (checked by CRC and size), then recompile and link gunblade.exe.

usage:
  python tools/build.py import <zip or folder> [<zip or folder> ...]
      copies the 17 files of MAME's gunblade set from zips or folders (found by CRC, any name) into roms/gunblade/
      and prints what is still missing
  python tools/build.py check       exit 0 when every ROM in roms/gunblade/ has the right CRC and size
  python tools/build.py findcc      print the first clang that can build here (each one is test-compiled)
  python tools/build.py build       recompile and link gunblade.exe (and copy SDL3.dll) in the project folder

Compiler: the first clang that test-builds here, from CLANG_DIR, tools/llvm*/bin, PATH, Program Files/LLVM or Visual
Studio's own clang (llvm-mingw, or an MSVC-target clang with Visual Studio's libraries). SDL3: tools/sdl3/SDL3-* (the SDL3-devel-*-VC zip). GB_JOBS = parallel compiles
(default: number of CPUs).
"""
import concurrent.futures
import glob
import os
import re
import shutil
import subprocess
import sys
import zipfile
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

ROM_DIR = 'roms/gunblade'
# MAME ROM_START( gunblade ) (Revision A), name: (CRC32, size)
ROMS = {
    'epr-18988a.15': (0xf63f1ad2, 0x80000), 'epr-18989a.16': (0xc1c84d65, 0x80000),
    'mpr-18974.11': (0xe29ecaff, 0x400000), 'mpr-18975.12': (0xd8187582, 0x400000),
    'mpr-18976.9': (0xc95c15eb, 0x400000), 'mpr-18977.10': (0xdb8f5b6f, 0x400000),
    'mpr-18986.29': (0x04820f7b, 0x400000), 'mpr-18987.30': (0x2419367f, 0x400000),
    'mpr-18980.17': (0x22345534, 0x400000), 'mpr-18981.21': (0x2544a33d, 0x400000),
    'mpr-18982.18': (0xd0a92b2a, 0x400000), 'mpr-18983.22': (0x1b4af982, 0x400000),
    'mpr-18985.27': (0xad6166e3, 0x400000), 'mpr-18984.25': (0x756f6f37, 0x400000),
    'epr-18990.31': (0x02b1b0d1, 0x80000),
    'mpr-18978.32': (0x0f78b3e3, 0x400000), 'mpr-18979.34': (0xf13ea36f, 0x400000),
}


# ---------------- ROMs ----------------
def good(name):
    p = os.path.join(ROM_DIR, name)
    crc, size = ROMS[name]
    return os.path.isfile(p) and os.path.getsize(p) == size and (zlib.crc32(open(p, 'rb').read()) & 0xffffffff) == crc


def missing():
    return [n for n in ROMS if not good(n)]


def sources(paths):
    """yield (name, crc or None, size, read()) for every file in the given zips / folders (zips inside folders too)"""
    for p in paths:
        p = p.strip().strip('"')
        if not p:
            continue
        if os.path.isdir(p):
            for dp, _, fs in os.walk(p):
                for f in fs:
                    fp = os.path.join(dp, f)
                    if f.lower().endswith('.zip'):
                        yield from sources([fp])
                    else:
                        yield f, None, os.path.getsize(fp), (lambda fp=fp: open(fp, 'rb').read())
        elif os.path.isfile(p) and zipfile.is_zipfile(p):
            z = zipfile.ZipFile(p)
            for i in z.infolist():
                if not i.is_dir():
                    yield os.path.basename(i.filename), i.CRC, i.file_size, (lambda z=z, i=i: z.read(i))
        else:
            print('not a zip or folder: %s' % p)


def cmd_import(paths):
    by_crc = {(c, s): n for n, (c, s) in ROMS.items()}
    os.makedirs(ROM_DIR, exist_ok=True)
    got = set(n for n in ROMS if good(n))
    bad = {}   # name: where, for files with a ROM's name but the wrong checksum or size
    for name, crc, size, read in sources(paths):
        if len(got) == len(ROMS):
            break
        if crc is None:   # a loose file: read it only when it could be one of the ROMs
            if (name in ROMS and name in got) or (name not in ROMS and size not in (0x80000, 0x400000)):
                continue
            data = read()
            crc = zlib.crc32(data) & 0xffffffff
        else:
            data = None
        n = by_crc.get((crc, size))
        if n and n not in got:
            data = read() if data is None else data
            if (zlib.crc32(data) & 0xffffffff, len(data)) == (crc, size):
                open(os.path.join(ROM_DIR, n), 'wb').write(data)
                got.add(n)
        elif not n and name in ROMS and name not in got:
            bad[name] = 'CRC %08x, %d bytes' % (crc, size)
    print('%d of %d ROM files in %s' % (len(got), len(ROMS), ROM_DIR))
    for n in ROMS:
        if n not in got:
            crc, size = ROMS[n]
            why = ('wrong file (%s; expected CRC %08x, %d bytes)' % (bad[n], crc, size)) if n in bad else 'not found'
            print('  missing %s: %s' % (n, why))


# ---------------- toolchain ----------------
def clang_candidates():
    """Every clang.exe the build could use, best first: CLANG_DIR, tools/llvm*, PATH, the LLVM installer's folder,
    the clang that comes with Visual Studio."""
    dirs = []
    if os.environ.get('CLANG_DIR'):
        dirs.append(os.environ['CLANG_DIR'])
    dirs += sorted(glob.glob(os.path.join(ROOT, 'tools', 'llvm*', 'bin')))
    out = [os.path.join(d, 'clang.exe') for d in dirs]
    w = shutil.which('clang')
    if w:
        out.append(w)
    for pf in (os.environ.get('ProgramFiles'), os.environ.get('ProgramFiles(x86)')):
        if pf:
            out.append(os.path.join(pf, 'LLVM', 'bin', 'clang.exe'))
            out += sorted(glob.glob(os.path.join(pf, 'Microsoft Visual Studio', '*', '*', 'VC', 'Tools', 'Llvm', 'x64', 'bin', 'clang.exe')), reverse=True)
    seen, res = set(), []
    for c in out:
        k = os.path.normcase(os.path.abspath(c))
        if os.path.isfile(c) and k not in seen:
            seen.add(k)
            res.append(c)
    return res


def clang_env(mingw):
    # an MSVC-target clang finds Visual Studio's headers and libraries itself; a stale INCLUDE would confuse it
    return dict(os.environ, INCLUDE=os.environ.get('INCLUDE', '') if mingw else '')


def clang_target(cc):
    t = subprocess.run([cc, '-dumpmachine'], capture_output=True, text=True).stdout.strip()
    return t, ('mingw' in t or 'windows-gnu' in t)


def clang_works(cc):
    """Compile and link a small windowed C program the way the build does (C headers, winmm, GUI subsystem)."""
    import tempfile
    t, mingw = clang_target(cc)
    d = tempfile.mkdtemp(prefix='gbcc')
    try:
        src = os.path.join(d, 't.c')
        open(src, 'w').write('#include <stdio.h>\n#include <math.h>\n#include <windows.h>\n#include <mmsystem.h>\n'
                             'int main(void) { printf("%f", sqrt(2.0)); return (int)timeGetTime() & 0; }\n')
        sub = ['-mwindows'] if mingw else ['-Wl,/subsystem:windows', '-Wl,/entry:mainCRTStartup']
        r = subprocess.run([cc, '-O1', '-std=c11', src, '-o', os.path.join(d, 't.exe'), '-lwinmm'] + sub,
                           capture_output=True, text=True, env=clang_env(mingw))
        return r.returncode == 0 and os.path.isfile(os.path.join(d, 't.exe'))
    except OSError:
        return False
    finally:
        shutil.rmtree(d, ignore_errors=True)


def find_clang(verbose=False):
    for c in clang_candidates():
        ok = clang_works(c)
        if verbose:
            print('  %s: %s' % (c, 'works' if ok else 'cannot build here'))
        if ok:
            return c
    raise SystemExit('no working clang found: run install.bat (it downloads LLVM into tools/), or set CLANG_DIR')


def find_sdl():
    def ver(d):
        return [int(x) for x in re.findall(r'\d+', os.path.basename(d))]
    for d in sorted(glob.glob(os.path.join(ROOT, 'tools', 'sdl3', 'SDL3-*')), key=ver, reverse=True):
        if os.path.isfile(os.path.join(d, 'include', 'SDL3', 'SDL.h')) and os.path.isfile(os.path.join(d, 'lib', 'x64', 'SDL3.lib')):
            return d
    raise SystemExit('SDL3 not found in tools/sdl3 (SDL3-*/include and lib/x64): run install.bat')


def run(args):
    print('  ' + ' '.join(os.path.basename(a) if i == 1 else a for i, a in enumerate(args[1:3], 1)))
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stdout.write(r.stdout[-3000:] + r.stderr[-3000:])
        raise SystemExit('failed: %s' % ' '.join(str(a) for a in args[:3]))
    if r.stdout.strip():
        print('    ' + r.stdout.strip().splitlines()[-1])


# ---------------- build ----------------
def build():
    m = missing()
    if m:
        raise SystemExit('missing or wrong ROMs in %s: %s' % (ROM_DIR, ', '.join(m)))
    cc = find_clang()
    sdl = find_sdl()
    target, mingw = clang_target(cc)
    print('compiler %s (%s), SDL3 %s' % (cc, target or '?', sdl))
    py = sys.executable
    G = os.path.join('work', 'build', 'gen')
    objdir = os.path.join('work', 'build', 'obj')
    for d in (G, objdir):
        if os.path.isdir(d):
            shutil.rmtree(d)
        os.makedirs(d)

    # program images and recompiled code (the same steps as build.sh)
    print('recompiling')
    run([py, 'work/mkprog.py', ROM_DIR, 'epr-18988a.15', 'epr-18989a.16', 'work/prog.bin'])
    run([py, 'work/mkcode.py'])
    run([py, 'tools/i960recomp.py', 'work/code.bin', G + '/i960', 'work/i960_known_entries.txt'])
    run([py, 'work/mksnd.py'])
    if not os.path.isfile('work/m68k_known_entries.txt'):
        open('work/m68k_known_entries.txt', 'w').close()
    run([py, 'tools/m68krecomp.py', 'work/snd.bin', G + '/m68k', 'work/m68k_known_entries.txt'])
    run([py, 'tools/sharcrecomp.py', 'work/prog.bin', '5b4f0', '1b2e', '30000:144', G + '/copro_gunblade.c',
         '--name', 'copro_gunblade_run'])

    base = ['-O1', '-std=c11', '-D_CRT_SECURE_NO_WARNINGS']
    GF = base + ['-Wno-unused-label', '-Wno-unused-variable']
    FL = base + ['-g', '-Wno-unused-function', '-I' + sdl + '/include', '-Isrc']
    jobs = [(G + '/copro_gunblade.c', 'copro_gunblade', base + ['-Wno-unused-label', '-Isrc/copro'])]
    for s in sorted(glob.glob(G + '/i960/*.c')):
        jobs.append((s, os.path.splitext(os.path.basename(s))[0], GF + ['-Isrc/cpu']))
    for s in sorted(glob.glob(G + '/m68k/*.c')):
        jobs.append((s, 'snd_' + os.path.splitext(os.path.basename(s))[0], GF + ['-Isrc/snd']))
    for s in ('src/cpu/i960_rt.c', 'src/board/model2.c', 'src/board/m2io.c', 'src/video/m2geo.c', 'src/script.c',
              'src/snd/m68k_rt.c', 'src/snd/scsp.c', 'src/snd/sndboard.c', 'src/video/m2video.c', 'src/video/glload.c',
              'src/platform/input_win.c', 'src/main_win.c'):
        jobs.append((s, os.path.splitext(os.path.basename(s))[0], FL))
    # an MSVC-target clang must not see other compilers' headers in INCLUDE (build.sh clears it too)
    env = clang_env(mingw)

    def compile_one(j):
        s, name, flags = j
        r = subprocess.run([cc] + flags + ['-c', s, '-o', os.path.join(objdir, name + '.o')],
                           capture_output=True, text=True, env=env)
        return s, r.returncode, r.stderr
    n = int(os.environ.get('GB_JOBS') or os.cpu_count() or 4)
    print('compiling %d files (%d at a time; the copro file takes longest)' % (len(jobs), n))
    errors = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, n)) as ex:
        for s, rc, err in ex.map(compile_one, jobs):
            if rc:
                errors += 1
                print('error in %s:\n%s' % (s, err[-2000:]))
    if errors:
        raise SystemExit('%d files failed to compile' % errors)

    exe = 'gunblade.exe'
    print('linking %s' % exe)
    sub = ['-mwindows'] if mingw else ['-Wl,/subsystem:windows', '-Wl,/entry:mainCRTStartup']
    libs = ['-lopengl32', '-lgdi32', '-luser32', '-lwinmm', os.path.join(sdl, 'lib', 'x64', 'SDL3.lib')]
    if os.path.isfile(exe):
        os.remove(exe)
    r = subprocess.run([cc, '-g'] + sorted(glob.glob(objdir + '/*.o')) + ['-o', exe] + libs + sub,
                       capture_output=True, text=True, env=env)
    if r.returncode:
        print(r.stdout[-3000:] + r.stderr[-3000:])
        raise SystemExit('link failed')
    dll = os.path.join(sdl, 'lib', 'x64', 'SDL3.dll')
    if not os.path.isfile('SDL3.dll') or open('SDL3.dll', 'rb').read() != open(dll, 'rb').read():
        shutil.copy(dll, 'SDL3.dll')
    print('built %s' % exe)


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == 'import':
        cmd_import(a[1:])
    elif a == ['check']:
        m = missing()
        print('ready' if not m else 'missing or wrong: ' + ', '.join(m))
        sys.exit(1 if m else 0)
    elif a == ['findcc']:
        try:
            print(find_clang(verbose=True))
        except SystemExit as e:
            print(e)
            sys.exit(1)
    elif a == ['build']:
        build()
    else:
        print(__doc__)
        sys.exit(2)
