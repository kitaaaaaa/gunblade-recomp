# Gunblade NY third-person mod: working notes

Goal (user, 2026-12-02): turn Gunblade NY from a rail shooter into a third-person shooter, with Virtual-On's robot
controls and physics. Decisions:
- controls and physics measured from **arcade Virtual-On: Cyber Troopers (Operation Moongate)**, Model 2B, MAME set `von`;
- the player is **a Virtual-On robot**;
- first milestone: **free movement in stage 1 with a chase camera and VO controls**; enemies keep their scripted
  behaviour for now.

Ground rules (user): the playable port stays untouched. This work lives on branch `tps-mod` in the worktree
`J:\gunblade-tps` (own `work\`, own exes); `J:\gunblade` stays on `main`. Understand a system before changing it;
every fact below gives its source (address, measurement). Unknowns are marked as such.

## Status

| step | state |
|---|---|
| find arcade VO ROMs | done: J:\gunblade-tps\von.zip = MAME `vonu` (all 22 CRCs match) |
| boot arcade VO on the toolchain | done: attract runs and renders (von/work/von.exe, von/work/von_boot.exe) |
| get past the coin to robot select | done: single-cabinet route (link board fitted, NOLINK), MACHINE SELECT and stage 1 render |
| two boards linked MASTER/SLAVE | link model built (M2_LINK); handshake not yet run (setting needs the test menu) |
| measure VO robot controls / movement | done in the decomp session: J:\von-decomp\docs\notes.md (robot object 0x503AD0, controls 0x25C50, movement 0x33440, actions 0x33190, machine parameters 0x19270[id]) |
| how Gunblade drives its rail camera | done for stage 1 (EASY area 1): chase of a runner on ROM polyline 0x31A70 (see "Gunblade rail camera") |
| autoplay through the game | done: EASY and HARD missions completed with continues (see "Autoplay") |
| free movement in stage 1 | not started |

## Facts already established in the Gunblade port (main)

- Player 1 gun: analog channels 0 (X) and 2 (Y); raw values stored at 0x532CE0 / 0x532CE2 (high byte 0x50), a float
  aim at 0x54011C (X) / 0x540120 (Y), X roughly linear in the raw value, Y inverted (measured on the mission screen).
- Crosshair screen position from the gun values (measured, both axes independent, same on the mission screen and in
  gameplay to 0.15 px): X 0x7B..0xEA -> 39.75..457.36 px (slope 4.0 -> 3.3 px/count), Y 0x26..0x9A -> 27.69..356.25 px
  (about 2.86 px/count). Tables: J:\gunblade\work\aim_x.txt, aim_y.txt.
- The copro (SHARC) is the recompiled game program, bit-identical to the reference interpreter; its 144 commands are
  not individually decoded yet. Matrix / vector work for the camera is likely there; not yet established.
- Mission select (frame ~1000-1500 after coin at 700, start at 800) picks EASY or HARD by where the gun points when the
  timer runs out (seen: up-left aim -> AREA 1 TIMES SQUARE, which is the EASY mission; see "Autoplay").
- Not every stretch after the start is interactive: around frame 2380-2400 (on the EASY path; earlier written as HARD) a 20-frame aim change had
  no effect (the stage intro).

## Gunblade rail camera (measured 2026-12-02)

Build: the worktree's own exes (`sh build.sh` in J:\gunblade-tps -> work\gunblade_boot.exe / gunblade.exe). Run:
`M2_EEPROM=nvram/gunblade_eeprom.bin M2_SCRIPT="700-706:in0=fe;800-806:in0=ef" work/gunblade_boot.exe roms/gunblade N`
(coin, start; stage 1 Times Square in play by frame ~2500; work\shots\g3200.png).
Debug aids added: `M2_GEOTRACE=<list>` (src/main.c sets m2geo_trace_frame: that list's commands with writer return
addresses), `M2_CAMLOG=<file>` (per frame, the view matrix written from return address m2geo_cam_writer = 0x6C000),
tools\campos.py (camera position from it).
- The world view matrix is the first op 0x0B of each list, written from 0x6C000 (chain 0x6C000 <- 0x6B8E8 <-
  0x75DAC); the 18 stage objects (op 0x01 from 0xE30EC) use it. Frame 3195: 184 commands, 75 matrices, 92 objects.
- Layout: m[0..8] rotation, m[9..11] translation; camera world position = -R t (the other order gives a jumping path).
- Stage 1: the camera moves 3.1 units per frame from about frame 3000 to 3400, then about 0.3 per frame; y 20..68;
  the rotation sways while it moves.
- Camera position at frame 3200 = (-1114.41, 24.00, -13428.39): found as three floats at work RAM **0x52A150** and
  **0x5401B4**. 0x540190..0x5401BC (12 words) is likely the view block (rotation then position); 0x52A150 is written
  by quad stores at 7 sites (generated i960_01.c, i960_04.c).

### How the camera is driven (workflow wglqklfc6, 4 readers + adversarial verifiers, 2026-12-02)

Correction first: stage 1 Times Square (stage index 0x53FFD8 = 5) is the **EASY** mission, not HARD (see "Autoplay").
Only that stage was measured below.
- **There is no camera rail table.** F_6E8F0 (called through pointer 0x532968 from 0x6BFA0) runs the camera every
  frame. Camera state = floats x,y,z at 0x52A150/154/158 + int16 angles 0x52A15C / 0x52A15E / 0x52A160 (65536 = 360 deg).
- Position mover: `callx [0x6B0E0 + [0x5401FC]*4]` at 0x6EE30 with g0 = 0x52A150; 0x5401FC = 0 throughout -> **0x6FDA0**,
  a damped chase. It steers the velocity 0x540090/94/98 toward the point *(0x540078) (= the look-at point 0x5401C0..C8
  during play), damping k = 0x5400A8 (0.018), gain 0x5400AC, horizontal cap 0x5329F8 (10.0 for stage 5) when
  0x532D48 == 2, then x += vx, z += vz (0x70478..0x7049C), y += vy (0x70380). Distance error = obj+0x58 - 0x5400B8,
  capped at 0x5329FC (800). A closed-loop re-implementation reproduced camera x,z over frames 2474-3440 to about 1 unit
  (max 9.1). Height (0x5400B4, vy) only partly decoded.
- What it follows: the object at pointer **0x508BF0** (0x508C00 in stage 1; 5 slots 0x508C00..0x509540, stride 0x250).
  Look-at 0x5401C0..C8 = obj+0xCC..0xD4 when obj+0x54 == 1, else obj position (y + 14.0); every ~300 frames with an
  inactive focus it steps to the next active slot. That object copies its position each frame (0x29300) from a runner
  task (obj+0x154 -> runner+0x98).
- Runners (task 0x49970, init 0x49670): each moves along the **ROM polyline at 0x31A70** (3,257 points of float x,y,z,
  10 units apart, to 0x3B31C; hard-coded address) by arc length +0x6C at speed +0x64 (settles at 3.0, 2.4..3.6 near
  others), with a lateral offset +0x74. Six runners were active at frame 3600. The camera runs about 32 units to one
  side and 16-32 above this polyline at about 3.1 units/frame: the "rail" is the runner's path, followed by the chase.
- Orientation: pitch-like 0x52A15C springs toward 0x52A170 = atan2(target y - cam y, horizontal distance) (exact on
  1118/1118 frames); yaw 0x52A15E follows a two-stage integer spring (0x5400C2 / 0x5400C0) toward 0x52A172
  = -atan2(dx, dz) (exact 1090/1090), updated only while obj+0x5C < 0.96; roll 0x52A160 = sway
  4864*sin(0x2000 + 80*[0x540088]) eased 1/32 per frame when 0x532D48 == 2 (exact 976/976). Which int16 is pitch / yaw /
  roll on screen is not established.
- Matrix: the copro builds it: cmd 8 (reset), 0x10 (identity), **0x62** (-[160], -[15C], -[15E]) at 0x6F288, **0x8C**
  (-x,-y,-z) at 0x6F59C; the view op 0x0B is written by the copro (cmd 57 from 0xE3020), not the i960. Cmd 0x49 returns
  the inverse into 0x540190..0x5401BC (0x5401B4 = camera position, rounding-level equal to 0x52A150). Camera forward ->
  0x5400E0..E8; world gun aim -> 0x540128..130. Logged matrices equal Ry(-yaw)*Rx(-pitch)*Rz(-roll) of the stored angles
  to 3e-5. The gun does not move the camera (byte-identical camera log with the gun held elsewhere).
- Objects are drawn as view x parent x local on the copro stack (push 5 / pop 6); cmd 0x7A replaces the matrix with a
  camera-space object (the gun aim object), so it will not follow a substituted world camera.
- Camera state is fed back (the next frame reads 0x52A150..160 again) and 0x5401B4 is read in about 60 places, so
  replacing the camera means writing 0x52A150..0x52A160 (before cmd 0x62/0x8C), not patching the matrix.
- Rail "stops" after about frame 3400 in the measured run were the player dying: life at 0x540114 (3 at start),
  hit timer 0x540180 (30 frames); at life 0 the game sets 0x532D48 = 3 and the camera creeps about 0.4 units/frame.
- Enemy waves: event list *0x504DD0 (per stage from 0x24070[s]), run once per frame inside 0x288B0; wait events check the
  live-enemy count 0x509E84; spawns fill the 5 slots 0x508C00.. from 12-byte records.
- Not established: other stages' paths (handler 0x47050 tasks not decoded), why updates went every 8 frames after
  about frame 3450 in one run, copro command semantics beyond matching numbers.
- Tools the agents left: work\agent_campath\gb_dbg.exe (DBG_RANGES / DBG_FRAMES: logs work-RAM writes with the
  generated-C line), work\agent_rail (write-trap build). Full results: the workflow's journal.jsonl (session files).

## Autoplay (measured 2026-12-02)

User request: play through the game as far as possible by aiming at targets and shooting; a fixed input script cannot
do it because the game changes with how fast enemies die. Built separately: `sh build_auto.sh` -> work\auto\
gunblade_auto.exe (headless) and gunblade_auto_win.exe (windowed); work\gunblade_boot.exe is not touched.
- src\video\m2geo.c tags each polygon (M2Poly.tag) with the writer return addresses of its op 0x01 object command,
  its model address and its object number in the frame; M2_POLYDUMP prints them.
- HUD objects are written from return address **0x6ADD0** (chain 0x6ADD0 / 0x6C0AC). Their window number changes per
  area (4 in EASY area 1, 3 in area 2), so the window is not usable to find them. Measured at frames 3200/4200/7600:
  the gun reticle is models **0x80CB22** (16 polygons) + **0x80CCAC** (6); the game marks enemies with rings drawn by
  other HUD models (0x8384AE white, 0x839999 / 0x839C63 red at frame 4200): 24 ring polygons, then 3-4 pointer
  triangles. Ring centre = the enemy (checked against the frame-4200 screenshot).
- src\autoplay.c (`M2_AUTOPLAY=<first frame>`): each frame, step the gun toward the ring centre nearest the reticle
  (dx/3.6, dy/2.86 counts, rounded; converges in 1-2 frames). `M2_AUTOHOLD=1` holds the trigger (pulsing it 4 on /
  4 off died in EASY area 2; holding cleared it). `M2_AUTOCOIN=300`: coin, then P1 start 30 frames later, every 300
  frames, to answer CONTINUE (the reticle stays up on that screen, so it cannot be detected that way).
  `M2_AUTOPRE=xx,yy`: gun held there before the first frame (mission select). `M2_AUTOLOG=<file>`.
  Windowed: `--shots N dir` saves a BMP every N frames; headless and windowed logs were identical to frame 3500.
- Mission select (gun when the timer runs out): 0,0 -> **EASY** "Rescue the UN HQ" (area 1 Times Square);
  cc,4a -> **HARD** "Big Apple Liberation" (area 1 Brooklyn Bridge).
- Results (coin 700, start 800, autoplay from 2400):
  - EASY, no continues: area 1 Times Square cleared (about frame 6500, three lives left), area 2 Midtown Manhattan
    cleared (~12800), area 3 cleared (~19600), died in area 4 Cargo Ship (CONTINUE at ~22400).
  - EASY with M2_AUTOCOIN: **MISSION COMPLETE** at about frame 25000, final result and name entry. No CONTINUE
    screen appeared in shots every 150 frames, but the coin inputs changed the run, so whether a continue was used is
    not established.
  - HARD, no continues: died in area 1 Brooklyn Bridge (CONTINUE at ~10800).
  - HARD with M2_AUTOCOIN: areas 1-3 played with three CONTINUE screens (about 18000, 26000, 26400), **MISSION
    COMPLETE** at about frame 27600, TOTAL RANK 1st, name entry; then the extra credits started a new EASY game.
  Contact sheets: work\auto\sheet8.png (EASY), sheet_h0.png / sheet_h1.png (HARD).

## Arcade Virtual-On (MAME `vonu`, Twin, USA Revision B) - verified 2026-12-02

ROMs: J:\gunblade-tps\von.zip, extracted to roms\vonu (gitignored); all 22 files match MAME `vonu` CRCs. The program
ROMs are the US Rev B pair epr-18828b/18829b (MAME `von`, Export, uses epr-18832/18833 instead). MAME lists every
VO set as MACHINE_NOT_WORKING.

i960 program image (von\work\prog.bin): 0x000000 = epr-18828b.15 / 18829b.16, 0x100000 = epr-18666.13 / 18667.14
(ROM_LOAD32_WORD pairs).
- start 0x930; IAC reinitialise block 0x8E0 -> 0x9F0; PRCB 0xB0 copied to 0x501800, interrupt table 0x1C20 copied to
  0x5018B0.
- fault table 0x1F0: system call 0x530, handlers 0x5E0 0x640 0x6A0 0x700 0x760 0x7C0 0x820 0x880.
- interrupt vectors: 0x12D0, 0x18B0, 0x1950, 0x19F0, 0x1AF0.

Copro (SHARC) upload: routine at 0x28F08, the same shape as Gunblade's (0x65810): IOP base 0x8C0000 (r4), source
r5 = 0x8C0000 + 0xFF8AB58C = **0x16B58C**, 0x2B1E halfwords = C6 0xE5F words; start word 8 (0x29010).
- copro program: 78-entry handler table at DM 0x30000 (78 distinct handlers), 3,559 reachable instructions, all
  decodable; dispatch as Gunblade (plain command number, start word 8 compared at 0x20121); main wait 0x20128.
- it uses instruction type 7 (`MODIFY (I,M)` with a compute) at 0x20350, 0x2035E, 0x20E59, which neither Power Sled
  nor Gunblade used: added to tools/sharcrecomp.py and tools/sharcsim.py (manual A-26: I += M).
- copro data ROM: mpr-18662.29 / mpr-18663.30, ROM_LOAD32_WORD -> von\work\copro_data.bin (4 MB, external DM 0x1C00000).

Controls (MAME von ports): twin sticks. IN1 = left stick (bits 4-7 down/up/right/left) + left shot (bit 0) + left
dash/turbo (bit 1); IN2 = right stick + right shot + right dash, same bit layout. These are digital (8-way) sticks.

### VO measurement build (von/)

`python von/setup_von.py` copies this worktree's src/tools/tests into von/ and applies VO's ROM layout (MAME
ROM_START( vonu ); polygon and texture regions filled with 0xFF first, as ROMREGION_ERASEFF), entry points, copro
(copro_von_run) and sound ROMs (epr-18670.31, mpr-18652.32 at 0, mpr-18653.34 at 0x400000); `von/build.sh` builds
von/work/von_boot.exe (headless) and von/work/von.exe (window). Run both from von/ (ROMs at ../roms/vonu).
- Recompiled copro vs interpreter: 382 random commands identical, 3,132 of 3,559 instructions executed (2026-12-02).
- i960: 2,222 functions found; one "unhandled" instruction at 0x19A0BC (memory opcode 0xFF, likely data).
- Sound program differs from Gunblade's; the 68000 recompiler finds the same 43 functions from the vectors (not yet
  checked further).

Link board (verified): after reset VO reads CN (0x1A14000, the mirror of 0x1A04000) at 0xC64B4. Bit 0 set -> it prints
"THERE IS NO COMMUNICATION BOARD!", stores 0xFF at 0x5770B0 and runs standalone; bit 0 clear -> it sets CN = 1 and waits
at 0xC6504 for FG bit 7 to clear (a link partner). The board code here answers like a fitted link board, so the VO build
models an empty slot instead (every link-board read = 0xFF, von/setup_von.py). The test-menu setting "NETWORK LINK
ATTRIBUTE" is backup SRAM byte 0x1D00028 (0 SLAVE, 1 MASTER, else NOLINK, shown by 0xF1DEC); a fresh backup RAM is
initialised by the game to 2 = NOLINK ("SEGA.AM#3.VRON." header at 0x1D00000), which on its own does not skip the
link-board start-up.

With the empty slot: 3,000 frames, copro 3.8M words in / 427k out, never starved, 493 polygons in 6 windows; attract
screens render (von/work/shots/v1500.png "GO AGAINST OTHER PLAYER!", v3000.png TODAY'S BEST PILOTS with Temjin).
Unexplained: the i960 writes to 0x1400000 (2,126 writes in 3,000 frames), not in MAME's 2B map; stored by the stub.

### Coin and start without a link partner (measured 2026-12-02)

Debug aid: `M2_WATCH=addr,addr,...` (src/main.c, boot test) prints the work-RAM words whenever one changes.
Run: `M2_SCRIPT="1600-1606:in0=fe;1700-1706:in0=ef"` (coin, then start), 2,600 frames.
- 0x503A00 = the arcade game state. Attract steps 0 -> 1 (739) -> 2 (740) -> 3/4 (1026/1027) -> 5/6 (1156/1157) -> 7
  (1296); the coin sets it to 0 (1608) and it stays 0. 0x504C98 counts frames after the coin.
- The start routine 0x18B10 (every frame after the coin) does nothing while the halfword **0x5024F4** is 0x10,
  0x13-0x14, 0x50-0x52, 0x62-0x63, 0x70-0x71, 0x90-0x91, 0xA0-0xA1 or 0xFE-0xFF. Otherwise it starts the game
  (0x503A10 = 0x293, 0x503A00 += 1, calls 0x1C578, 0x1CA28, 0x1EB10, 0x1EB90, 0x1EC50).
- 0x5024F4 is written in the vblank code at 0x1438-0x15A8, from the link-board flag byte **0x5770B0** (set by the
  link check at 0xC64B4, see above):
  - 0x5770B0 = 0: 0x5024F4 = 0xFE (also 0x502BF4);
  - 0x5770B0 = 1 (link board present): 0x1A12000 (0x700 bytes) is copied to 0x5032F0 after writing a check word
    (0x5032F2 = (0x5032F2 + 3) x 1823, and that xor 0xAE5E -> 0x503846), 0x1A12700 (0x700 bytes) is copied to 0x501CE0, and when
    0x501CE2 xor 0xAE5E equals 0x502236 the block is copied on to 0x5024F0. So 0x5024F4 is word 4 of the **other
    board's** block in the link RAM, and 0x5032F4 (this board's own state, 0x10 in attract) is what this board
    sends. If the check fails, 0x5024F4 = 0xFF (r6);
  - 0x5770B0 anything else (0xFF = no board): 0x5024F4 = 0xFF.
- Measured: 0x5770B0 = 0 until frame 603, 0xFF from 603; 0x5024F4 = 0xFE from 304, 0xFF from 604 on.
- So with no link board the start routine never starts a game: **arcade VO needs a link partner (the other board
  of the Twin cabinet) to get past the coin.** 0x19090 also checks the partner's state (0x5024F4 = 0x21 with this
  board's 0x503A00 at 8-12 or 27).

Correction (code search 2026-12-02, three readers + two checkers each): only 0x5024F4 = 0xFF makes 0x18B10 wait. The
other listed values (0xFE included) take the branch at 0x18C4C: with 0x503A04 = 0 it sets 0x5032F4 = 0x23,
0x503A7C = 0, 0x503A00 = 3 (state table 0x18A10: 3 = 0xCF2A0) and the game goes on alone. 0x18B10 reads no input: the
coin with enough credit is what starts it.

### Single-cabinet route: link board fitted + NETWORK LINK ATTRIBUTE = NOLINK (measured 2026-12-02)

- 0x18920 (from the re-init at 0x18634) maps backup byte 0x1D00028 to 0x5770B1: 0 (SLAVE) -> 2 and 0x503A04 = 1;
  1 (MASTER) -> 1; anything else -> 3. Then the link check 0xC64A0: CN bit 0 set -> 0xFF (no board, start blocked);
  board present -> CN = 1, wait at 0xC6504 for FG bit 7 = 0, clear 0x5024F0/0x5032F0, print the role. For 3 it prints
  "THIS IS STANDALONE MACHINE" and returns with 0x5770B0 = 0, so 0x5024F4 = 0xFE and the start goes to state 3.
- Fresh backup RAM gets 0x1D00028 = 2 (defaults copied from ROM 0x22A0 by 0x22C0, then 2 stored at 0x22DC).
- So the plain arcade single-cabinet game needs a link board that answers (CN bit 0 = 0, FG bit 7 toggling), not a
  partner game. Measured with the link model below (two processes, both NOLINK): coin at 1600 -> 0x503A00 = 3 at
  1627, 0x5032F4 = 0x23; frame 1650 MACHINE SELECT (von/work/shots/sa1650.png, VR.TEMJIN highlighted for 1P, timer
  19); frame 2450 stage 1 fight with HUD, Temjin vs an enemy (sa2450.png).
- Unknown: whether a real comm board with no cable toggles FG bit 7. In this model zfg toggles only while the other
  board's process is attached, so the single-cabinet route currently runs with a second (headless) board process.

Backup settings checksum: 0x22F0 (block g0 at 0x1D00016 + g0 x 0x20C) stores the 16-bit result of 0x3120(block, 1, 34)
at 0x1D00014 + g0 x 0x20C; 0x2330 copies 0x20C bytes from 0x1D00000 to 0x1D0020C. Editing 0x1D00028 in a backup file
by hand fails the check and the game restores the defaults (measured: 1 and 0 both came back as 2). MASTER/SLAVE
must be set through the test menu (or with the game's own checksum, not yet decoded).

### Link model (two boards, M2_LINK)

src/board/model2.c: `M2_LINK=<name>:<0|1>` runs this process as board 0 or 1 of a link. The link board's firmware
(EPR-18643A, present in the set as epr-18643a.7 but not emulated) is modelled as MAME's M2COMM_SIMULATION
(ref/mame/m2comm.cpp: cn_w, comm_tick at vblank, read_fg, frame sync on); MAME's TCP sockets are replaced by two
message queues in a shared memory block `Local\m2link_<name>`. Without M2_LINK the VO build keeps the empty slot.
VO's side of the handshake (0xC6624-0xC6714): waits for FG bit 7 set, writes its role to shared byte 1, reads frame
size (shared 0x12, 0xE00 from the board) and writes half of it (0x700) as the receive offset (shared 0x14), then
waits for status byte 0 = 1 and total nodes (byte 3) = 2 ("Network Total Nodes", "Network Check Success").
Each frame the vblank code sends 0x1A12000 (0x700 bytes, from 0x5032F0) and reads the partner's block at 0x1A12700.
Debug: `M2_LINKLOG=1`. `M2_BACKUP=<file>`: backup SRAM loaded from / saved to a file. von/relink.sh rebuilds only
model2.c / main.c / main_win.c. Not yet run: a MASTER + SLAVE pair (needs the setting, see the checksum above).

Moongate (PS2 port, release v0.3.0, `PS2X_INPUT_SCRIPT='start@950,circle@1250..3050'`, watch 0x513104/0x513108):
mode 1 (attract, subs 0/1/3/4) -> 2 (PS2 menu) -> 3 -> 4 (arcade game) with subs 3, 4, 5, 6, 7, 8, 9, 0xA, 0xB,
0x15, 0x13, 0x14, 0xC in that order. Which screen each sub is: not yet matched.

### Recording and sound commands (measured 2026-12-02)

- gunblade_auto_win.exe: `M2_RECORD=<command>` pipes every frame (raw bottom-up BGR24, client size) to that command,
  e.g. ffmpeg to an ffv1 .mkv; `M2_RECFROM=<frame>` starts writing at that frame; `M2_WAV=<file>` records the sound
  board (it then runs synced to emulated time, so the WAV lines up with the frames: 57.524 fps = 25 MHz / 434600 cycles).
  The windowed recording, the headless run with sound, and the earlier runs gave identical autoplay logs.
- Main board -> sound board bytes (`M2_SNDLOG=<file>`, src/board/model2.c) are 3-byte packets `ae cmd arg`.
  cmd 0x10 = music track, measured on the HARD run: 0x07 area 1, 0x15 area 2, 0x0C area 3 (Grand Army Plaza),
  0x09 area 4 (Midtown Night), 0x02 area 1/2 boss, 0x0D area 3 boss, 0x0E final boss, 0x05 area result,
  0x04 / 0x08 at coin / mission select. cmd 0x11 / 0x12 are the frequent effect sounds; 0x14 / 0x15 not identified.
- `M2_SNDONLY=<frame>`: from that frame only cmd 0x10 packets reach the sound board, giving the music without effects
  (rendered area 3 track: work\auto\rec\music3.wav from frame 13962). Its timing drifts up to ~0.1 s against the
  full game mix over 35 s; cause not established.
- Highlight reel: work\auto\rec\make_highlight.py (segment list = game frames) -> hl_silent.webm, hl_music.webm.
