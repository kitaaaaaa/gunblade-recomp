# ADSP-2106x SHARC compute-operation encodings (Appendix B transcription)

Source: *ADSP-2106x SHARC User's Manual* rev 2.1, `J:\powersled\docs\manual\adsp2106x_um_rev2.1.pdf`,
Appendix B "Compute Operation Reference", manual pages B-1 .. B-84 = **PDF pages 503 .. 586**
(PDF page = 502 + B-page number). Appendix C (Numeric Formats) begins on PDF p587.

Every value below was read from the page images. PDF pages 503-577 come from
`J:\powersled\docs\manual\pages\pNNN.png`. Pages 578-586 had no pre-rendered image (the
`pages` folder stops at p577), so they were rendered from the PDF with PyMuPDF at 110/200 dpi
into the session scratchpad and read from there. p586 (B-84) is blank.
Nothing is filled in from other sources. Statements marked **[derived]** are arithmetic or
cross-checks of manual values, not manual text. Items marked **[not in App. B]** or
**[ambiguous]** are gaps or unclear points. Do not resolve them without another source.

Bit numbering: bit 22 is the MSB of the 23-bit compute field, bit 0 is the LSB. Opcode
binaries are written as the manual writes them (MSB first, grouped in nibbles).

---

## 1. Compute-field layouts

### 1.1 Single-function (p503, p504)

```
22 | 21 20 | 19 .. 12 | 11 .. 8 | 7 .. 4 | 3 .. 0
 0 |  CU   |  OPCODE  |   RN    |   RX   |   RY
```
- Bit 22 = 0 (single function). Bit 22 = 1 selects the multifunction / MR-transfer formats below.
- CU (p504): `00` = ALU, `01` = multiplier, `10` = shifter. CU=`11` is not listed **[not in App. B]**.
- OPCODE: 8 bits (tables in section 2).
- The operation runs in the unit selected by CU. RX and RY are the x/y operand registers, RN is the result register (p503).
  "In some shifter operations, data register RN is used both as a destination for a result operand
  and as source for a third input operand" (p504). These are the `Rn = Rn OR ...` forms.
- Register numbers are 4-bit register-file indices R0-R15 / F0-F15. The same register is called F when
  treated as floating point and R when treated as fixed point. "The F and R prefixes do not affect the
  32-bit (or 40-bit) data transfer" (p505, repeated p555).

### 1.2 MR register transfer (p554, B-52)

```
22 | 21 20 19 18 17 | 16 | 15 .. 12 | 11 .. 8 | 7 .. 0
 1 |  0  0  0  0  0 |  T |    AI    |   RK    | (blank in diagram)
```
- T: direction. 0 = to register file (Rk = MR), 1 = to MR register (MR = Rk).
- RK: data register. AI: MR register select:

| AI   | MR register |
|------|-------------|
| 0000 | MR0F |
| 0001 | MR1F |
| 0010 | MR2F |
| 0100 | MR0B |
| 0101 | MR1B |
| 0110 | MR2B |

AI = 0011, 0111 and 1xxx are not listed. Bits 7-0 are drawn empty, with no value given **[not in App. B]**.
- Syntax: `MR0F = Rn`, `MR1F = Rn`, `MR2F = Rn`, `MR0B = Rn`, `MR1B = Rn`, `MR2B = Rn` and the
  reverse `Rn = MR0F` ... `Rn = MR2B`.
- Function: a transfer *to* MR puts the fixed-point field of Rn into that MR register. The FP extension
  field of Rn is ignored. A transfer *from* MR puts the MR register into the fixed-point field of Rn and
  sets Rn's FP extension field to all 0s.
- Flags: MN, MV, MU, MI all cleared.
- **[derived]** Bits 21-16 here are `00000T`, which is multifunction opcode 000000 or 000001.
  Table B.7 (section 4.2) uses no opcode below 000100, so the two formats do not overlap.

### 1.3 Multifunction formats (p578-p585)

Register-group restriction (Figure B.1, p578; repeated p582, p585):

| Input        | Allowed sources        |
|--------------|------------------------|
| Multiplier X | R3-R0 (F3-F0)          |
| Multiplier Y | R7-R4 (F7-F4)          |
| ALU X        | R11-R8 (F11-F8)        |
| ALU Y        | R15-R12 (F15-F12)      |

Result registers (RM, RA, RS) can be any register-file location (p582, p585).

**Dual add/subtract, fixed point** (p579): `Ra = Rx + Ry, Rs = Rx - Ry`
```
22 | 21 20 | 19 18 17 16 | 15 .. 12 | 11 .. 8 | 7 .. 4 | 3 .. 0
 0 |  0 0  |  0  1  1  1 |    RS    |   RA    |   RX   |   RY
```
**Dual add/subtract, floating point** (p580): `Fa = Fx + Fy, Fs = Fx - Fy`
```
22 | 21 20 | 19 18 17 16 | 15 .. 12 | 11 .. 8 | 7 .. 4 | 3 .. 0
 0 |  0 0  |  1  1  1  1 |    FS    |   FA    |   FX   |   FY
```
The dual add/subtract diagrams have full 4-bit RX/RY fields, and the text says nothing about
register-group limits for them. Figure B.1's restriction is described for "multifunction
computations" in general (p578) **[ambiguous]**: it is unclear whether the R8-R15 restriction
applies to standalone dual add/subtract, given the 4-bit fields.
**[derived]** This format sits inside the single-function ALU space (bit 22=0, CU=00). It takes
ALU OPCODE values 0111 xxxx (0x70-0x7F) and 1111 xxxx (0xF0-0xFF), where the low opcode nibble is RS.

**Parallel multiplier & ALU, fixed point** (p581) and **floating point** (p582):
```
22 | 21 .. 16 | 15 .. 12 | 11 .. 8 | 7 6 | 5 4 | 3 2 | 1 0
 1 |  OPCODE  |  RM/FM   |  RA/FA  | RXM | RYM | RXA | RYA     (FXM/FYM/FXA/FYA for float)
```
6-bit OPCODE from Table B.7 (section 4.2). Multiplier operands come from RXM, RYM. The multiplier
result goes to RM. ALU operands come from RXA, RYA. The ALU result goes to RA (p582).

**Parallel multiplier & dual add/subtract** (p584):
```
fixed:  22 | 21 20 | 19 .. 16 | 15 .. 12 | 11 .. 8 | 7 6 | 5 4 | 3 2 | 1 0
         1 |  1 0  |    RS    |    RM    |   RA    | RXM | RYM | RXA | RYA
float:   1 |  1 1  |    FS    |    FM    |   FA    | FXM | FYM | FXA | FYA
```
- Fixed syntax: `Rm=R3-0 * R7-4 (SSFR), Ra=R11-8 + R15-12, Rs=R11-8 - R15-12`
- Float syntax: `Fm=F3-0 * F7-4, Fa=F11-8 + F15-12, Fs=F11-8 - F15-12`
- The multiplier result goes to RM (FM). The ALU sum goes to RA (FA) and the difference to RS (FS) (p584).
- **[derived]** All Table B.7 opcodes have bit 21 = 0, so bits 22..21 = `11` always mean this format.

**2-bit multifunction register fields (RXM/RYM/RXA/RYA)** **[not in App. B]**: Appendix B gives
only the allowed four-register groups above. It does **not** state how the 2-bit value maps to a
register within its group (for example 00 = R0 / R4 / R8 / R12). Confirm this from Appendix A
(instruction formats) or the Computation Units chapter before relying on it.

---

## 2. Single-function opcode tables

Notation used for flag effects: "set if ..., else cleared" unless the manual says otherwise. ALU flags
are AZ AU AN AV AC AS AI, multiplier flags MN MV MU MI, shifter flags SZ SV SS.

**MODE1 bit naming in Appendix B:** Appendix B refers to "the ALU saturation mode bit in MODE1",
"the rounding mode bit", "the rounding boundary bits" and "the MODE1 register TRUNC bit". It
names only TRUNC and gives no bit positions. The names ALUSAT and RND32 and the MODE1 bit numbers
are **[not in App. B]**.

### 2.1 ALU fixed-point (CU=00), Table B.1 (p504), details p506-p525

Common text for every fixed-point ALU op unless noted: the result goes in the fixed-point field of
Rn, and **the floating-point extension field in Rn is set to all 0s**.

"Standard add flags" below means: AZ set if fixed-point output all 0s. AU cleared. AN set if MSB of
output is 1. AV set if XOR of the carries of the two most significant adder stages is 1. AC set if
carry from the most significant adder stage is 1. AS cleared. AI cleared.
"Logic flags" means: AZ set if output all 0s. AN set if output MSB is 1. AU, AV, AC, AS, AI cleared.

| Opcode (bin) | Hex | Syntax | Page | Result / saturation | Flags |
|---|---|---|---|---|---|
| 0000 0001 | 0x01 | `Rn = Rx + Ry` | p506 | Rx+Ry. ALU saturation mode: positive overflow returns 0x7FFFFFFF, negative overflow returns 0x80000000 | standard add |
| 0000 0010 | 0x02 | `Rn = Rx - Ry` | p507 | Rx-Ry. Saturation as above (both directions) | standard add |
| 0000 0101 | 0x05 | `Rn = Rx + Ry + CI` | p508 | Rx+Ry+AC ("Adds with carry (AC from ASTAT)"). Saturation both directions | standard add |
| 0000 0110 | 0x06 | `Rn = Rx - Ry + CI - 1` | p509 | Rx-Ry with borrow ("AC - 1 from ASTAT"). Saturation both directions | standard add |
| 0000 1001 | 0x09 | `Rn = (Rx + Ry)/2` | p510 | (Rx+Ry)/2. "Rounding is to nearest (IEEE) or by truncation, as defined by the rounding mode bit in the MODE1 register." No saturation text | AZ, AN, AC as standard. **AV cleared**. AU, AS, AI cleared |
| 0000 1010 | 0x0A | `COMP(Rx, Ry)` | p511 | No register result. Shifts ASTAT bits 24-31 right (bit 24 overwritten). The MSB of ASTAT (bit 31) is set if X > Y (= ~AZ AND ~AN), else cleared. Applies to both fixed and FP compares | AZ set if Rx == Ry. AN set if Rx < Ry. AU, AV, AC, AS, AI cleared |
| 0010 0101 | 0x25 | `Rn = Rx + CI` | p512 | Rx+AC. Saturation: **only positive overflow** mentioned (returns 0x7FFFFFFF) | standard add |
| 0010 0110 | 0x26 | `Rn = Rx + CI - 1` | p513 | Rx + (AC - 1). Saturation text: "positive overflows return the maximum positive number (0x7FFF FFFF)". This is printed as-is; negative saturation is not mentioned **[ambiguous]** | standard add |
| 0010 1001 | 0x29 | `Rn = Rx + 1` | p514 | Rx+1. Saturation: overflow returns 0x7FFFFFFF | standard add |
| 0010 1010 | 0x2A | `Rn = Rx - 1` | p515 | Rx-1. Saturation: underflow returns 0x80000000 | standard add |
| 0010 0010 | 0x22 | `Rn = -Rx` | p516 | Two's-complement negate. Negating 0x80000000 overflows. Saturation: overflow returns 0x7FFFFFFF | standard add (the manual omits "otherwise cleared" on AZ/AN/AV for this op only) |
| 0011 0000 | 0x30 | `Rn = ABS Rx` | p517 | Absolute value. ABS(0x80000000) overflows. Saturation: overflow returns 0x7FFFFFFF | standard add, except **AS set if Rx is negative**, else cleared |
| 0010 0001 | 0x21 | `Rn = PASS Rx` | p518 | Rx passed through | logic |
| 0100 0000 | 0x40 | `Rn = Rx AND Ry` | p519 | bitwise AND | logic |
| 0100 0001 | 0x41 | `Rn = Rx OR Ry` | p520 | bitwise OR | logic |
| 0100 0010 | 0x42 | `Rn = Rx XOR Ry` | p521 | bitwise XOR | logic |
| 0100 0011 | 0x43 | `Rn = NOT Rx` | p522 | bitwise complement | logic |
| 0110 0001 | 0x61 | `Rn = MIN(Rx, Ry)` | p523 | smaller of the two | logic |
| 0110 0010 | 0x62 | `Rn = MAX(Rx, Ry)` | p524 | larger of the two | logic |
| 0110 0011 | 0x63 | `Rn = CLIP Rx BY Ry` | p525 | Rx if \|Rx\| < \|Ry\|. Otherwise \|Ry\| if Rx is positive, -\|Ry\| if Rx is negative | logic |

Appendix B does not state whether MIN/MAX/CLIP/COMP compare signed (two's complement) or unsigned.
Two's complement is stated only for negate **[not in App. B]**.

### 2.2 ALU floating-point (CU=00), Table B.2 (p505), details p526-p546

"Standard FP add flags" means: AZ set if the post-rounded result is a denormal (unbiased exponent
< -126) or zero. AU set if the post-rounded result is a denormal. AN set if the result is negative.
AV set if the post-rounded result overflows (unbiased exponent > +127). AC and AS cleared. AI as listed.

"Standard FP add rounding" means: rounding is to nearest (IEEE) or by truncation, to a 32-bit or a
40-bit boundary, as set by the rounding-mode and rounding-boundary bits in MODE1. Post-rounded
overflow returns ±Infinity (round-to-nearest) or ±NORM.MAX (round-to-zero). A post-rounded
denormal returns ±Zero. Denormal inputs are flushed to ±Zero. A NAN input returns an all-1s result.

| Opcode (bin) | Hex | Syntax | Page | Result / mode dependence | Flags |
|---|---|---|---|---|---|
| 1000 0001 | 0x81 | `Fn = Fx + Fy` | p526 | Normalized sum. Standard FP add rounding | std FP add. AI set if either input is NAN, or inputs are **opposite-signed** Infinities |
| 1000 0010 | 0x82 | `Fn = Fx - Fy` | p527 | Fx-Fy. Standard FP add rounding | std FP add. AI set if either input is NAN, or inputs are **like-signed** Infinities |
| 1001 0001 | 0x91 | `Fn = ABS (Fx + Fy)` | p528 | \|Fx+Fy\|. Rounding as standard, but overflow returns **+**Infinity / **+**NORM.MAX and a post-rounded denormal returns **+**Zero. Denormal inputs flushed to ±Zero. NAN returns all 1s | AZ, AU, AV as std. **AN cleared**. AI: NAN or opposite-signed Infinities |
| 1001 0010 | 0x92 | `Fn = ABS (Fx - Fy)` | p529 | \|Fx-Fy\|. Same + sign rules as above | as above. AI: NAN or **like-signed** Infinities |
| 1000 1001 | 0x89 | `Fn = (Fx + Fy)/2` | p530 | Sum divided by 2 "by decrementing the exponent of the sum before rounding". Standard FP add rounding | std FP add. AI: NAN or opposite-signed Infinities |
| 1000 1010 | 0x8A | `COMP(Fx, Fy)` | p531 | Same ASTAT bits 24-31 shift and MSB rule as fixed COMP | AZ set if equal. AN set if Fx < Fy. AU, AV, AC, AS cleared. **AI set if either input is NAN** |
| 1010 0010 | 0xA2 | `Fn = -Fx` | p532 | Complements the sign bit. Denormal flushed to ±Zero. NAN returns all 1s | AZ set if result is ±Zero. AN set if result negative. AU, AV, AC, AS cleared. AI set if input NAN |
| 1011 0000 | 0xB0 | `Fn = ABS Fx` | p533 | Sets the sign bit to 0. Denormal inputs flushed to **+Zero**. NAN returns all 1s | AZ set if result +Zero. AU, AN, AV, AC cleared. **AS set if input negative**. AI set if input NAN |
| 1010 0001 | 0xA1 | `Fn = PASS Fx` | p534 | Pass. Denormal flushed to ±Zero. NAN returns all 1s | AZ set if ±Zero. AN set if negative. AU, AV, AC, AS cleared. AI set if NAN |
| 1010 0101 | 0xA5 | `Fn = RND Fx` | p535 | Rounds to a **32-bit boundary**. Nearest or truncation per the rounding mode bit. Overflow returns ±Infinity (nearest) or ±NORM.MAX (round-to-zero). Denormal flushed to ±Zero. NAN returns all 1s | AZ set if ±Zero. AN set if negative. AV set if post-rounded overflow (exp > +127). AU, AC, AS cleared. AI set if NAN |
| 1011 1101 | 0xBD | `Fn = SCALB Fx BY Ry` | p536 | Adds the two's-complement integer in Ry to Fx's exponent. Overflow returns ±Infinity (nearest) or ±NORM.MAX (round-to-zero). Denormal result returns ±Zero. Denormal inputs flushed to ±Zero. NAN returns all 1s | AZ set if result denormal (exp < -126) or zero. AU set if post-rounded result denormal. AN set if negative. AV set if overflow (exp > +127). AC, AS cleared. AI set if input NAN (manual typo: "an otherwise cleared") |
| 1010 1101 | 0xAD | `Rn = MANT Fx` | p537 | Mantissa (fraction with explicit hidden bit, no sign), unsigned magnitude, left-justified **1.31** in the fixed-point field of Rn. Rounding modes ignored (result exact). Denormal flushed to ±Zero. NAN or Infinity returns all 1s (-1 signed) | AZ set if result zero. AU, AN, AV, AC cleared. AS set if input negative. AI set if input NAN or Infinity |
| 1100 0001 | 0xC1 | `Rn = LOGB Fx` | p538 | Unbiased exponent (FP exponent - 127) as a two's-complement fixed-point integer. **Saturation off:** ±Infinity returns FP +Infinity, ±Zero returns FP -Infinity. **Saturation on:** ±Infinity returns 0x7FFFFFFF, ±Zero returns 0x80000000. Denormal flushed to ±Zero. NAN returns all 1s | AZ set if fixed result zero. AU cleared. AN set if result negative. AV set if input is Infinity or Zero. AC, AS cleared. AI set if NAN |
| 1101 1001 | 0xD9 | `Rn = FIX Fx BY Ry` | p539 | see FIX/TRUNC block below | see below |
| 1100 1001 | 0xC9 | `Rn = FIX Fx` | p539 | | |
| 1101 1101 | 0xDD | `Rn = TRUNC Fx BY Ry` | p539 | | |
| 1100 1101 | 0xCD | `Rn = TRUNC Fx` | p539 | | |
| 1101 1010 | 0xDA | `Fn = FLOAT Rx BY Ry` | p540 | see FLOAT block below | see below |
| 1100 1010 | 0xCA | `Fn = FLOAT Rx` | p540 | | |
| 1100 0100 | 0xC4 | `Fn = RECIPS Fx` | p541 | see RECIPS below | see below |
| 1100 0101 | 0xC5 | `Fn = RSQRTS Fx` | p542 | see RSQRTS below | see below |
| 1110 0000 | 0xE0 | `Fn = Fx COPYSIGN Fy` | p543 | Fy's sign copied onto Fx (exponent and mantissa unchanged). Denormal flushed to ±Zero. NAN returns all 1s | AZ set if ±Zero. AN set if negative. AU, AV, AC, AS cleared. AI set if either input NAN |
| 1110 0001 | 0xE1 | `Fn = MIN(Fx, Fy)` | p544 | Smaller. NAN returns all 1s. MIN(+0, -0) = **-Zero**. Denormals flushed to ±Zero | AZ set if ±Zero. AN set if negative. AU, AV, AC, AS cleared. AI set if either NAN |
| 1110 0010 | 0xE2 | `Fn = MAX(Fx, Fy)` | p545 | Larger. MAX(+0, -0) = **+Zero**. Otherwise as MIN | as MIN |
| 1110 0011 | 0xE3 | `Fn = CLIP Fx BY Fy` | p546 | Fx if \|Fx\| < \|Fy\|. Otherwise \|Fy\| if Fx is positive, -\|Fy\| if Fx is negative. NAN returns all 1s. Denormals flushed to ±Zero | as MIN |

**FIX / TRUNC** (p539):
- Converts Fx to a two's-complement 32-bit fixed-point integer.
- FIX: if **MODE1 TRUNC bit = 1**, FIX truncates the mantissa toward **-Infinity**. If TRUNC = 0, FIX
  rounds toward the nearest integer. The same page also says "For the FIX operation, rounding is to
  nearest (IEEE) or by truncation, as defined by the rounding mode bit in MODE1."
- TRUNC always truncates toward **0**, and the TRUNC bit does not affect it.
- With a scale factor (BY Ry), the two's-complement integer in Ry is added to Fx's exponent **before**
  conversion. The result is right-justified (32.0) in the fixed-point field of Rn. The FP extension is
  set to all 0s.
- Saturation mode on: positive overflow and +Infinity return 0x7FFFFFFF. Negative overflow and
  -Infinity return 0x80000000.
- A NAN returns a floating-point all-1s result. Saturation off: Infinity or overflow returns a
  floating-point all-1s result.
- All positive underflows return zero. Negative underflows return zero when rounded to nearest, and
  -1 (0xFF FFFF FF00, a 40-bit value) when rounded by truncation.
- Flags:
  - AZ set if the fixed result is zero.
  - AU set if the **pre-rounded** result is a denormal.
  - AN set if the fixed result is negative.
  - AV set if the conversion shifts the mantissa left, i.e. exponent + scale bias > 157 (127+31-1), or the input is ±Infinity.
  - AC, AS cleared.
  - AI set if the input is NAN, or (saturation off) either input is Infinity or the result overflows.

**FLOAT** (p540):
- Converts fixed-point Rx to floating point. With BY Ry, the two's-complement Ry is added to the exponent of the FP result.
- Rounding: nearest or truncation by the rounding mode, **to a 40-bit boundary regardless of the
  rounding-boundary bits**.
- Overflow returns ±Infinity (nearest) or ±NORM.MAX (round-to-zero). Underflow returns ±Zero.
- Flags:
  - AZ set if the result is denormal (exp < -126) or zero.
  - AU set if the post-rounded result is denormal.
  - AN set if negative.
  - AV set if overflow (exp > 127). The manual has no "otherwise cleared" here.
  - AC, AS, AI cleared.
- Appendix B does not say whether Rx is treated as signed. It does not say for scaled FLOAT either **[not in App. B]**.

**RECIPS** (p541):
- 8-bit-accurate seed for 1/Fx. The mantissa comes from a ROM table indexed by the 7 MSBs of the Fx
  mantissa (hidden bit excluded).
- Unbiased exponent of the result = -e - 1, where e is Fx's unbiased exponent. The sign is the sign of the input.
- ±Zero returns ±Infinity and sets overflow. If Fx's unbiased exponent > +125, the result is ±Zero. NAN returns all 1s.
- Flags:
  - AZ set if the result is ±Zero (exp of Fx > +125).
  - AU cleared.
  - AN set if the input is negative.
  - AV set if the input is ±Zero.
  - AC, AS cleared.
  - AI set if NAN.
- **The ROM seed table contents are not in Appendix B [not in App. B]**.
- p541 also prints a Newton/convergence division sequence (F0=num, F12=den, F11=2.0).

**RSQRTS** (p542):
- 4-bit-accurate seed for 1/sqrt(Fx). The mantissa comes from a ROM table indexed by the LSB of the
  **biased** exponent of Fx concatenated with the 6 MSBs of the mantissa (hidden bit excluded).
- Unbiased exponent of the result = -INT[e/2] - 1. The sign is the sign of the input.
- ±Zero returns ±Infinity and sets overflow. +Infinity returns +Zero. A NAN or a negative nonzero input returns all 1s.
- Flags:
  - AZ set if the result is +Zero (Fx = +Infinity).
  - AU cleared.
  - AN set if the input is **-Zero**.
  - AV set if the input is ±Zero.
  - AC, AS cleared.
  - AI set if the input is negative and nonzero, or NAN.
- **The ROM table is not in Appendix B [not in App. B]**.

Appendix B gives no explicit result for ±Infinity inputs to most FP ALU ops (other than those quoted
above) **[not in App. B]**.

### 2.3 Multiplier (CU=01), Table B.3 (p547), Tables B.4/B.5 (p548), details p549-p555

Opcode bit letters (legend, p547):
- `y` = y-input, 1 = signed, 0 = unsigned
- `x` = x-input, 1 = signed, 0 = unsigned
- `f` = format, 1 = fractional, 0 = integer
- `r` = rounding, 1 = yes, 0 = no

| Opcode pattern | Syntax | Page |
|---|---|---|
| 01yx f00r | `Rn = Rx * Ry mod2` | p549 |
| 01yx f10r | `MRF = Rx * Ry mod2` | p549 |
| 01yx f11r | `MRB = Rx * Ry mod2` | p549 |
| 10yx f00r | `Rn = MRF + Rx * Ry mod2` | p550 |
| 10yx f01r | `Rn = MRB + Rx * Ry mod2` | p550 |
| 10yx f10r | `MRF = MRF + Rx * Ry mod2` | p550 |
| 10yx f11r | `MRB = MRB + Rx * Ry mod2` | p550 |
| 11yx f00r | `Rn = MRF - Rx * Ry mod2` | p551 |
| 11yx f01r | `Rn = MRB - Rx * Ry mod2` | p551 |
| 11yx f10r | `MRF = MRF - Rx * Ry mod2` | p551 |
| 11yx f11r | `MRB = MRB - Rx * Ry mod2` | p551 |
| 0000 f00x | `Rn = SAT MRF mod1` | p552 |
| 0000 f01x | `Rn = SAT MRB mod1` | p552 |
| 0000 f10x | `MRF = SAT MRF mod1` | p552 |
| 0000 f11x | `MRB = SAT MRB mod1` | p552 |
| 0001 100x | `Rn = RND MRF mod1` | p553 |
| 0001 101x | `Rn = RND MRB mod1` | p553 |
| 0001 110x | `MRF = RND MRF mod1` | p553 |
| 0001 111x | `MRB = RND MRB mod1` | p553 |
| 0001 0100 (0x14) | `MRF = 0` | p554 |
| 0001 0110 (0x16) | `MRB = 0` | p554 |
| 0011 0000 (0x30) | `Fn = Fx * Fy` (floating point) | p555 |
| (none, see 1.2) | `MR = Rn` / `Rn = MR` | p554 |

Notes:
- Pattern 01yx f01r (`Rn = MRB`-style plain multiply) is not listed.
- **[derived]** Ranges: 0x40-0x7F multiply, 0x80-0xBF MR + multiply, 0xC0-0xFF MR - multiply,
  0x00-0x0F SAT, 0x18-0x1F RND.
- The text dump (`um.txt`) misplaces "0011 0000" beside `MR = Rn`. The image (p547) shows that
  `MR = Rn` / `Rn = MR` have no opcode in this table, and 0011 0000 belongs to `Fn = Fx * Fy`.

**mod2** (Table B.4, p548). The modifier letters are written x-sign, y-sign, I/F, optional R. The
opcode bits are `--yx f--r`:

| mod2 | Opcode bits |
|---|---|
| (SSI) | --11 0--0 |
| (SUI) | --01 0--0 |
| (USI) | --10 0--0 |
| (UUI) | --00 0--0 |
| (SSF) | --11 1--0 |
| (SUF) | --01 1--0 |
| (USF) | --10 1--0 |
| (UUF) | --00 1--0 |
| (SSFR) | --11 1--1 |
| (SUFR) | --01 1--1 |
| (USFR) | --10 1--1 |
| (UUFR) | --00 1--1 |

**[derived]** Consistency check: (SUI) means x signed and y unsigned, giving y=0 and x=1. This
matches `yx`=01, so bit 5 = y-signed and bit 4 = x-signed. Integer-with-rounding (f=0, r=1) has no
mod2 entry. Rounding applies to fractional data only (p549). mod2 is optional. The default when it
is omitted is **[not in App. B]**.

**mod1** (Table B.5, p548):

| mod1 | Opcode bits | Note |
|---|---|---|
| (SI) | ---- 0--1 | for SAT only |
| (UI) | ---- 0--0 | for SAT only |
| (SF) | ---- 1--1 | |
| (UF) | ---- 1--0 | |

So bit 3 = f and bit 0 = signed. RND's opcode has bit 3 fixed at 1, so only (SF) and (UF) fit RND.

**Multiply semantics** (p549-p551):
- Multiplies the fixed-point fields of Rx and Ry. If rounding is specified (fractional only), the result is rounded.
- If Rn is the destination, only the part with the same format as the inputs is transferred: **bits
  31-0 for integer, bits 63-32 for fractional**. Rn's FP extension is set to 0.
- If MRF or MRB is the destination, the entire **80-bit** result is placed there.
- For MR± forms, the product is added to or subtracted from the specified MR. The destination MR must
  be the same MR register that provided the input.
- Flags:
  - MN set if the result is negative.
  - MV set if the upper bits are not all zeros (signed or unsigned) or not all ones (signed). Number
    of upper bits: signed fractional = 33, signed integer = 49, unsigned fractional = 32, unsigned integer = 48.
  - MU set if the upper 48 bits of a fractional result are all zeros (signed or unsigned) or all ones
    (signed) and the lower 32 bits are not all zeros. Integer results do not underflow.
  - MI cleared.
  - **[ambiguous]** The MV sentence is printed exactly as "not all zeros (signed or unsigned result)
    or ones (signed result)".

**SAT MR** (p552):
- "If the value of the specified MR register is greater than the maximum value for the specified data
  format, the multiplier sets the result to the maximum value. Otherwise, the MR value is unaffected."
- Destination rules are the same as for multiply (Rn gets 31-0 integer / 63-32 fractional, MR gets 80 bits).
- Saturation toward the negative minimum is not described **[not in App. B]**.
- Flags: MN set if negative. **MV cleared**. MU as for multiply. MI cleared.

**RND MR** (p553):
- "Rounds the specified MR value to nearest at bit 32 (the MR1-MR0 boundary)." Destination rules are the same.
- Flags: as for multiply (MN, MV, MU as above, MI cleared).

**MRF/MRB = 0** (p554):
- Clears all 80 bits (MR2, MR1, MR0).
- Flags: MN, MV, MU, MI cleared.

**Fn = Fx * Fy** (p555):
- Multiplies FP Fx and Fy and places the result in Fn.
- Flags:
  - MN set if negative.
  - MV set if unbiased exponent > 127.
  - MU set if unbiased exponent < -126.
  - MI set if either input is NAN, or the inputs are ±Infinity and ±Zero.
- **Appendix B gives no rounding-mode, rounding-boundary, overflow-value, denormal or NAN-result
  description for the FP multiply [not in App. B]**.

### 2.4 Shifter (CU=10), Table B.6 (p556), details p557-p577

The shifter operates on the 32-bit fixed-point field (bits 39-8 of the 40-bit register) (p556).

| Opcode (bin) | Hex | Syntax | Page |
|---|---|---|---|
| 0000 0000 | 0x00 | `Rn = LSHIFT Rx BY Ry\|<data8>` | p557 |
| 0010 0000 | 0x20 | `Rn = Rn OR LSHIFT Rx BY Ry\|<data8>` | p558 |
| 0000 0100 | 0x04 | `Rn = ASHIFT Rx BY Ry\|<data8>` | p559 |
| 0010 0100 | 0x24 | `Rn = Rn OR ASHIFT Rx BY Ry\|<data8>` | p560 |
| 0000 1000 | 0x08 | `Rn = ROT Rx BY Ry\|<data8>` | p561 |
| 1100 0100 | 0xC4 | `Rn = BCLR Rx BY Ry\|<data8>` | p562 |
| 1100 0000 | 0xC0 | `Rn = BSET Rx BY Ry\|<data8>` | p563 |
| 1100 1000 | 0xC8 | `Rn = BTGL Rx BY Ry\|<data8>` | p564 |
| 1100 1100 | 0xCC | `BTST Rx BY Ry\|<data8>` | p565 |
| 0100 0100 | 0x44 | `Rn = FDEP Rx BY Ry\|<bit6>:<len6>` | p566 |
| 0110 0100 | 0x64 | `Rn = Rn OR FDEP Rx BY Ry\|<bit6>:<len6>` | p567 |
| 0100 1100 | 0x4C | `Rn = FDEP Rx BY Ry\|<bit6>:<len6> (SE)` | p568 |
| 0110 1100 | 0x6C | `Rn = Rn OR FDEP Rx BY Ry\|<bit6>:<len6> (SE)` | p569 |
| 0100 0000 | 0x40 | `Rn = FEXT Rx BY Ry\|<bit6>:<len6>` | p570 |
| 0100 1000 | 0x48 | `Rn = FEXT Rx BY Ry\|<bit6>:<len6> (SE)` | p571 |
| 1000 0000 | 0x80 | `Rn = EXP Rx` | p572 |
| 1000 0100 | 0x84 | `Rn = EXP Rx (EX)` | p573 |
| 1000 1000 | 0x88 | `Rn = LEFTZ Rx` | p574 |
| 1000 1100 | 0x8C | `Rn = LEFTO Rx` | p575 |
| 1001 0000 | 0x90 | `Rn = FPACK Fx` | p576 |
| 1001 0100 | 0x94 | `Fn = FUNPACK Rx` | p577 |

Modifiers: (SE) = sign extension of the deposited or extracted field. (EX) = extended exponent extract.

Common text: for all ops writing Rn, "The floating-point extension field of Rn is set to all 0s".
For FDEP/FEXT this is the 40-bit word bits 7-0.

- **LSHIFT** (p557):
  - Logical shift of Rx by the 32-bit value in Ry or by data8.
  - Two's-complement count: positive shifts left, negative shifts right. data8 is -128..127 ("from off-scale right to off-scale left").
  - Flags: SZ set if the result is zero. SV set if the input is shifted left by more than 0. SS cleared.
- **OR LSHIFT** (p558): same shift, then the result is ORed with the fixed-point field of Rn and written to Rn. Flags as LSHIFT.
- **ASHIFT** (p559): arithmetic shift with the same count rules. Flags: SZ zero result. SV left shift > 0. SS cleared.
- **OR ASHIFT** (p560): ASHIFT then OR into Rn. Flags as ASHIFT.
- **ROT** (p561):
  - Rotate. Positive rotates left, negative rotates right. data8 is -128..127.
  - Flags: SZ set if the result is zero. SV cleared. SS cleared.
- **BCLR / BSET / BTGL** (p562-p564):
  - Clear, set or toggle bit (Ry value or data8) of Rx, result in Rn. data8 is 0..31.
  - If the position is > 31 or < 0, no bit is changed.
  - Flags: SZ set if the output is 0. SV set if the bit position > 31. SS cleared.
  - These are distinct from the BIT CLR/SET/TGL system-register instructions (Appendix E).
- **BTST** (p565):
  - Tests bit (Ry or data8) of Rx. No register result. Position > 31 or < 0 tests no bit.
  - Flags: SZ cleared if the tested bit is 1, set if it is 0 **or if the position > 31**. SV set if position > 31. SS cleared.
- **FDEP** (p566):
  - Deposits a right-aligned field of len6 bits from Rx into Rn, starting at bit position bit6
    (referenced from the LSB of the 32-bit field). Bits left and right of the deposited field are set to 0.
  - bit6 and len6 are each 0..63, giving field lengths 0..32 and positions 0 to off-scale left.
  - Example: len6=14, bit6=13 deposits Rx's 14 bits into Rn bits 34-21 of the 40-bit word.
  - Flags: SZ set if the output is 0. SV set if any bits are deposited left of the 32-bit field (len6 + bit6 > 32). SS cleared.
- **OR FDEP** (p567): deposited field ORed bitwise with Rn and written back. Flags as FDEP.
- **FDEP (SE)** (p568):
  - As FDEP, but the MSBs of Rn are sign-extended by the MSB of the deposited field, unless that MSB is off-scale left. Bits to the right are 0.
  - Flags as FDEP.
- **OR FDEP (SE)** (p569): sign-extended field ORed with Rn. Flags as FDEP.
- **FEXT** (p570):
  - Extracts len6 bits of Rx starting at bit6 and places them right-aligned in Rn. Bits to the left are 0. Ranges as FDEP.
  - Flags: SZ set if output 0. SV set if any bits are extracted from left of the 32-bit field (len6 + bit6 > 32). SS cleared.
- **FEXT (SE)** (p571): as FEXT, with Rn's MSBs sign-extended by the field MSB unless that MSB comes from off-scale left. Flags as FEXT.
- **EXP** (p572):
  - Exponent of fixed-point Rx, placed in the **shf8 field** of Rn.
  - Value = two's complement of (# leading sign bits in Rx - 1).
  - Flags: SZ set if the exponent is 0. SV cleared. SS set if Rx is negative (bit 31 = 1).
- **EXP (EX)** (p573):
  - Assumes Rx is an ALU result. If AV is set, places +1 in shf8. Otherwise computes as EXP.
  - Flags: SZ set if the exponent is 0. SV cleared. SS set if AV XOR Rx bit 31 = 1.
- **LEFTZ** (p574):
  - Number of leading 0s of Rx, placed in the **bit6 field** of Rn.
  - Flags: SZ set if Rx MSB is 1. SV set if the result is 32. SS cleared.
- **LEFTO** (p575):
  - Number of leading 1s, placed in the bit6 field of Rn.
  - Flags: SZ set if Rx MSB is 0. SV set if the result is 32. SS cleared.
- **FPACK** (p576):
  - IEEE 32-bit Fx is converted to a 16-bit float (sign, 4-bit exponent, 11-bit mantissa) in the low 16 bits of the 32-bit field of Rn.
  - With exp = source (biased) exponent:
    - 135 < exp: largest magnitude representation.
    - 120 < exp <= 135: exponent = MSB of source exponent concatenated with its 3 LSBs. Packed fraction = rounded upper 11 bits of the source fraction.
    - 109 < exp <= 120: exponent = 0. Packed fraction = upper (source exponent - 110) bits of the source fraction, prefixed by zeros and the hidden 1. The packed fraction is rounded.
    - exp < 110: packed word all zeros.
    - The sign is unchanged in all cases.
  - Flags: SZ cleared. SV set if overflow occurs. SS cleared.
  - The rounding method for "rounded" is not specified **[not in App. B]**.
- **FUNPACK** (p577):
  - 16-bit float in Rx is converted to IEEE 32-bit.
  - 0 < exp <= 15: exponent = 3 LSBs of source exponent, prefixed by its MSB and four copies of the complement of the MSB. Fraction = source fraction with 12 zeros appended.
  - exp = 0: exponent = 120 - N, where N = leading zeros in the source fraction. Fraction = remainder of the source fraction, zero-padded, with the hidden 1 stripped.
  - Sign unchanged.
  - Flags: SZ, SV, SS cleared.
  - **[ambiguous]** The page heading says `Fx = FUNPACK Rn` and the body says "stored in Fx", but the syntax line and Table B.6 say `Fn = FUNPACK Rx`.

**Register-sourced bit6/len6** (diagrams on p566, p568, p570): in Ry (40-bit word), len6 sits in the
field labelled between bit marks 19 and 13, and bit6 between marks 13 and 7. The diagram labels
mark field edges only. Read as 40-bit bits 19-14 (len6) and 13-8 (bit6), i.e. fixed-point-field
bits 11-6 and 5-0. That reading is **[derived]** from the label placement.
The position of the **shf8** field used by EXP is not drawn in Appendix B **[not in App. B]**.

---

## 3. Shifter-immediate (shiftimm)

What Appendix B says (p556):
- "Two-input shifter operations can take their y-input from the register file or from immediate data
  provided in the instruction. Either form uses the same opcode."
- The immediate form ("immediate shift" or "shifter immediate") "is allowed only with instruction
  type 6, which has an immediate data field in its opcode for this purpose." All other instruction
  types take the y-input from the register file.
- The immediate is `<data8>` for LSHIFT/ASHIFT/ROT and their OR forms (-128..127) and for
  BCLR/BSET/BTGL/BTST (0..31). It is `<bit6>:<len6>` for the FDEP/FEXT family (each 0..63).

**The bit layout of the shiftimm field (where data8 or bit6/len6 sit inside the type-6 instruction,
and how the 8-bit shifter opcode is carried there) is not shown in Appendix B [not in App. B].**
It belongs to the instruction-type-6 format in Appendix A, which is outside this transcription.

---

## 4. Multifunction combinations

### 4.1 Dual add/subtract (p579, p580)

| Form | Fixed bits | Syntax |
|---|---|---|
| fixed | b22=0, b21-20=00, b19-16=0111 | `Ra = Rx + Ry, Rs = Rx - Ry` |
| float | b22=0, b21-20=00, b19-16=1111 | `Fa = Fx + Fy, Fs = Fx - Fy` |

**Fixed point** (p579):
- Sum goes to Ra, difference to Rs. FP extensions of Ra and Rs are set to 0.
- Saturation mode: positive overflow returns 0x7FFFFFFF, negative overflow returns 0x80000000.
- Flags:
  - AZ set if either output is all 0s.
  - AU cleared.
  - AN set if the output MSB is 1 for either output.
  - AV set if the XOR of the carries of the two most significant adder stages is 1 for either output.
  - AC set if the carry from the most significant stage is 1 for either output.
  - AS, AI cleared.

**Floating point** (p580):
- Normalized sum goes to Fa, difference to Fs. Rounding is standard FP add rounding (nearest or truncation, 32- or 40-bit boundary from MODE1).
- Overflow returns ±Infinity or ±NORM.MAX. A post-rounded denormal returns ±Zero. Denormal inputs are flushed. NAN returns all 1s.
- Flags:
  - AZ set if either post-rounded result is denormal (exp < -126) or zero.
  - AU set if either is denormal.
  - AN set if either is negative.
  - AV set if either overflows (exp > +127).
  - AC, AS cleared.
  - AI set if either input is NAN, or if **both inputs are Infinities**.

### 4.2 Parallel multiplier/ALU, Table B.7 (p583). 6-bit OPCODE in bits 21-16, bit 22 = 1

| OPCODE | Hex (6-bit) | Syntax |
|---|---|---|
| 000100 | 0x04 | `Rm=R3-0 * R7-4 (SSFR), Ra=R11-8 + R15-12` |
| 000101 | 0x05 | `Rm=R3-0 * R7-4 (SSFR), Ra=R11-8 - R15-12` |
| 000110 | 0x06 | `Rm=R3-0 * R7-4 (SSFR), Ra=(R11-8 + R15-12)/2` |
| 001000 | 0x08 | `MRF=MRF + R3-0 * R7-4 (SSF), Ra=R11-8 + R15-12` |
| 001001 | 0x09 | `MRF=MRF + R3-0 * R7-4 (SSF), Ra=R11-8 - R15-12` |
| 001010 | 0x0A | `MRF=MRF + R3-0 * R7-4 (SSF), Ra=(R11-8 + R15-12)/2` |
| 001100 | 0x0C | `Rm=MRF + R3-0 * R7-4 (SSFR), Ra=R11-8 + R15-12` |
| 001101 | 0x0D | `Rm=MRF + R3-0 * R7-4 (SSFR), Ra=R11-8 - R15-12` |
| 001110 | 0x0E | `Rm=MRF + R3-0 * R7-4 (SSFR), Ra=(R11-8 + R15-12)/2` |
| 010000 | 0x10 | `MRF=MRF - R3-0 * R7-4 (SSF), Ra=R11-8 + R15-12` |
| 010001 | 0x11 | `MRF=MRF - R3-0 * R7-4 (SSF), Ra=R11-8 - R15-12` |
| 010010 | 0x12 | `MRF=MRF - R3-0 * R7-4 (SSF), Ra=(R11-8 + R15-12)/2` |
| 010100 | 0x14 | `Rm=MRF - R3-0 * R7-4 (SSFR), Ra=R11-8 + R15-12` |
| 010101 | 0x15 | `Rm=MRF - R3-0 * R7-4 (SSFR), Ra=R11-8 - R15-12` |
| 010110 | 0x16 | `Rm=MRF - R3-0 * R7-4 (SSFR), Ra=(R11-8 + R15-12)/2` |
| 011000 | 0x18 | `Fm=F3-0 * F7-4, Fa=F11-8 + F15-12` |
| 011001 | 0x19 | `Fm=F3-0 * F7-4, Fa=F11-8 - F15-12` |
| 011010 | 0x1A | `Fm=F3-0 * F7-4, Fa=FLOAT R11-8 by R15-12` |
| 011011 | 0x1B | `Fm=F3-0 * F7-4, Fa=FIX F11-8 by R15-12` |
| 011100 | 0x1C | `Fm=F3-0 * F7-4, Fa=(F11-8 + F15-12)/2` |
| 011101 | 0x1D | `Fm=F3-0 * F7-4, Fa=ABS F11-8` |
| 011110 | 0x1E | `Fm=F3-0 * F7-4, Fa=MAX (F11-8, F15-12)` |
| 011111 | 0x1F | `Fm=F3-0 * F7-4, Fa=MIN (F11-8, F15-12)` |

- Unlisted 6-bit values 000000-000011, 000111, 001011, 001111, 010011 and 010111 are not
  defined in Table B.7. 000000/000001 coincide with the MR-transfer format (section 1.2).
- Only MRF appears in multifunction. No MRB forms are listed.
- The mod2 is fixed per row: (SSFR) for Rm destinations and (SSF) for MRF destinations.
- Each component behaves as its single-function counterpart: "For detailed information about a
  particular operation, see the individual descriptions under Single-Function Operations" (p581).
- Flag behaviour specific to multifunction is not described separately **[not in App. B]**.

### 4.3 Parallel multiplier and dual add/subtract (p584)

| Bits 22-20 | Syntax |
|---|---|
| 1 10 | `Rm=R3-0 * R7-4 (SSFR), Ra=R11-8 + R15-12, Rs=R11-8 - R15-12` |
| 1 11 | `Fm=F3-0 * F7-4, Fa=F11-8 + F15-12, Fs=F11-8 - F15-12` |

Layout as in section 1.3: RS/FS is bits 19-16 and RM/FM bits 15-12. For the multiply semantics see
section 2.3. For the dual add/subtract semantics see section 4.1 (p584 refers to both).

---

## 5. Summary of gaps and ambiguities

1. PDF pages 578-586 had no pre-rendered image and were rendered from the PDF for this transcription.
   All pages p503-p586 were readable. None was unclear.
2. The mapping of 2-bit multifunction register fields to registers is not stated in Appendix B.
3. The shiftimm (type-6) bit layout is not in Appendix B. Only the usage rules are.
4. Whether the Figure B.1 register restriction applies to standalone dual add/subtract, whose diagram has 4-bit RX/RY fields.
5. The positions and names of the MODE1 bits (ALUSAT, RND32, TRUNC position) are not given. Only "TRUNC bit" is named.
6. The RECIPS/RSQRTS ROM tables are not given.
7. FP multiply has no rounding, overflow-value or NAN-result description in Appendix B.
8. `Rn = Rx + CI - 1` saturation text mentions positive overflow only (printed as-is).
9. SAT MR describes only the "greater than maximum" case.
10. The position of the shf8 field is not drawn. The Ry bit6/len6 field edges are read from the diagram label positions.
11. FUNPACK uses inconsistent register naming (heading `Fx = FUNPACK Rn` vs syntax `Fn = FUNPACK Rx`).
12. Signedness of fixed-point MIN/MAX/CLIP/COMP and of FLOAT's input is not stated.
13. The text dump `um.txt` misplaces the 0011 0000 opcode beside `MR = Rn`. The image shows it is `Fn = Fx * Fy`.
