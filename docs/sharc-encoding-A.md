# ADSP-2106x SHARC instruction encodings (from User's Manual Rev 2.1, Appendix A)

Source: `docs/manual/adsp2106x_um_rev2.1.pdf`, Appendix A "Instruction Set Reference".
PDF page = A-page + 446 (A-1 = PDF p447, A-12 = PDF p458, A-55 = PDF p501).

Method: every page from PDF p447 to p502 was viewed as an image. In addition, for every opcode
diagram, the field boundaries were read from the PDF's own vector data: the x-positions of the box
divider lines were matched against the x-positions of the printed bit-number labels. The bit ranges
below come from that and match the images. Pages p458-p502 are the supplied renders. Pages p447-p457
(A-1..A-11) were rendered from the same PDF, because the opcode-notation definitions (A.3) are on
them. Appendix B (compute field contents) was not read.

Conventions in this file:
- Bit 47 = MSB of the 48-bit instruction word, bit 0 = LSB.
- `-` = a box drawn empty in the manual. A.3 (p454) says: "Bits which are unspecified are ignored
  when the processor decodes the instruction, but are reserved for future use."
- Literal 0/1 values are the fixed opcode bits printed in the diagram.

---

## 0. General notes from the manual

- A.1 (p447) says: "The instructions are numbered from 1 to 23." The appendix itself defines
  types 1-24 (type 24 = CJUMP/RFRAME, p500-p501). **There is no type 25** in this manual. The type
  number "corresponds to the opcode recognized by the ADSP-2106x device" (p447).
- Data moves between the MR registers and the register file count as multiplier operations, so they
  are in the COMPUTE field (Appendix B), not in Appendix A (p447).
- Sub-variants (3a-3d, 4a-4d, 6a/6b, 14a/b, 15a/b, 19a/b) are syntax forms of one encoding. The
  form is chosen by bit fields (U, D, and for 19 bit 39), not by a separate opcode. See the summary
  on p448-p450.
- **Memory/packing:** Appendix A does not say how the 48-bit instruction word is stored or packed in
  memory. Related statements found:
  - Type 14: DM addresses are 32 bits (0 to 2^32-1) and PM addresses are 24 bits (p486).
  - Type 15: the DM modifier is 32 bits and the PM modifier is 24 bits (p487).
  - Type 16: the 32-bit immediate goes into the MS 32 bits of the 40-bit memory word, and the
    LS 8 bits are zeros (p488).
  - Type 17: if the ureg is 40 bits wide, the data goes into the MS 32 bits and the LS 8 bits are
    zeros (p489).
  - Type 19: the immediate is 32 bits for DAG1 and 24 bits for DAG2 (p494).

---

## 1. Universal register codes (A.4, A-12/A-13, PDF p458-p459)

The UREG code is 8 bits, b7..b0. Figure A.1 (Map 1) has b7=0 and Figure A.2 (Map 2) has b7=1.
The columns are b7b6b5b4 and the rows are b3b2b1b0. Cells left empty in the figure are listed as
"(blank)": the manual assigns no register to them.

### Map 1 (b7 = 0), Figure A.1, p458

| b3..b0 | 0000 (0x0_) | 0001 (0x1_) | 0010 (0x2_) | 0011 (0x3_) | 0100 (0x4_) | 0101 (0x5_) | 0110 (0x6_) | 0111 (0x7_) system regs |
|---|---|---|---|---|---|---|---|---|
| 0000 | R0  | I0  | M0  | L0  | B0  | (blank) | FADDR    | USTAT1 |
| 0001 | R1  | I1  | M1  | L1  | B1  | (blank) | DADDR    | USTAT2 |
| 0010 | R2  | I2  | M2  | L2  | B2  | (blank) | (blank)  | (blank) |
| 0011 | R3  | I3  | M3  | L3  | B3  | (blank) | PC       | (blank) |
| 0100 | R4  | I4  | M4  | L4  | B4  | (blank) | PCSTK    | (blank) |
| 0101 | R5  | I5  | M5  | L5  | B5  | (blank) | PCSTKP   | (blank) |
| 0110 | R6  | I6  | M6  | L6  | B6  | (blank) | LADDR    | (blank) |
| 0111 | R7  | I7  | M7  | L7  | B7  | (blank) | CURLCNTR | (blank) |
| 1000 | R8  | I8  | M8  | L8  | B8  | (blank) | LCNTR    | (blank) |
| 1001 | R9  | I9  | M9  | L9  | B9  | (blank) | (blank)  | IRPTL  |
| 1010 | R10 | I10 | M10 | L10 | B10 | (blank) | (blank)  | MODE2  |
| 1011 | R11 | I11 | M11 | L11 | B11 | (blank) | (blank)  | MODE1  |
| 1100 | R12 | I12 | M12 | L12 | B12 | (blank) | (blank)  | ASTAT  |
| 1101 | R13 | I13 | M13 | L13 | B13 | (blank) | (blank)  | IMASK  |
| 1110 | R14 | I14 | M14 | L14 | B14 | (blank) | (blank)  | STKY   |
| 1111 | R15 | I15 | M15 | L15 | B15 | (blank) | (blank)  | IMASKP |

The same codes as a flat list:
- 0x00-0x0F R0-R15 (R/F register file; p452 lists R15-R0 as fixed-point and F15-F0 as
  floating-point names for the same locations)
- 0x10-0x1F I0-I15
- 0x20-0x2F M0-M15
- 0x30-0x3F L0-L15
- 0x40-0x4F B0-B15
- 0x50-0x5F (blank)
- 0x60 FADDR, 0x61 DADDR, 0x62 (blank), 0x63 PC, 0x64 PCSTK, 0x65 PCSTKP, 0x66 LADDR,
  0x67 CURLCNTR, 0x68 LCNTR, 0x69-0x6F (blank)
- 0x70 USTAT1, 0x71 USTAT2, 0x72-0x78 (blank), 0x79 IRPTL, 0x7A MODE2, 0x7B MODE1, 0x7C ASTAT,
  0x7D IMASK, 0x7E STKY, 0x7F IMASKP

### Map 2 (b7 = 1), Figure A.2, p459

All cells in columns 1000-1111 are blank except column 1101 (0xD_):
- 0xDB PX (48-bit PX1/PX2 combination)
- 0xDC PX1 (bus exchange 1, 16 bits)
- 0xDD PX2 (bus exchange 2, 32 bits)
- 0xDE TPERIOD
- 0xDF TCOUNT

All other codes 0x80-0xFF are blank.

Read-only, per p452: PC, FADDR, DADDR.

### SREG (system register code, used by type 18)

- A.3 (p457) defines SREG as "System Register code, 0 - 15 (see 'Universal Register Codes' on the
  next page)". In type 18 the SREG field is 4 bits wide (bits 35-32).
- The only "System Registers" in the register-code figure are column 0111 of Map 1. The manual
  does **not** state in words that SREG equals the low nibble (b3..b0) of those 0x7_ codes. That is
  the only reading consistent with a 4-bit field that points at that figure, but it is an inference,
  not a stated rule. On that reading: 0 USTAT1, 1 USTAT2, 9 IRPTL, 10 MODE2, 11 MODE1, 12 ASTAT,
  13 IMASK, 14 STKY, 15 IMASKP, and 2-8 blank.

### Field value notes (A.3, p454-p457)

- UREG: "Universal Register code, 0 - 256" (sic; the fields are 8 bits wide).
- DREG: register file locations 0-15.
- DMI / DMM: I / M register numbers for DAG1, "0 - 7".
- PMI / PMM: I / M register numbers for DAG2, "8 - 15". The PMI/PMM fields in the diagrams are
  only 3 bits wide. The manual does not state the field-to-register mapping in words. The +8
  offset is implied by "8 - 15" but not spelled out. Type 19 (p495) is the only place that states
  it: "I=0-7 for I0-I7 (for DAG1), I=0-7 for I8-I15 (for DAG2)".
- I and M fields in types 3, 4, 6, 7 and 16 are also 3 bits wide, with G choosing DM/DAG1 or
  PM/DAG2. Those pages do not restate the register mapping. Per notation G: 0 = "DAG1 or Data
  Memory" and 1 = "DAG2 or Program Memory". Syntax: Ia/Mb = I0-I7/M0-M7 (DAG1) and Ic/Md =
  I8-I15/M8-M15 (DAG2) (p451).

---

## 2. Condition / termination codes (COND, TERM: 5-bit, 0-31)

Appendix A lists the mnemonics only (A-5, p451) and defines COND and TERM as "0 - 31"
(p454, p457). **Appendix A has no numeric table.** The numbered table is Table 3.2
"Condition & Loop Termination Codes" in Chapter 3, Program Sequencing, page 3-8 (**PDF p80**).
The values below come from it.

| No. | Mnemonic | Description | True if |
|---|---|---|---|
| 0 | EQ | ALU equal zero | AZ = 1 |
| 1 | LT | ALU less than zero | Note 1 |
| 2 | LE | ALU less than or equal zero | Note 2 |
| 3 | AC | ALU carry | AC = 1 |
| 4 | AV | ALU overflow | AV = 1 |
| 5 | MV | Multiplier overflow | MV = 1 |
| 6 | MS | Multiplier sign | MN = 1 |
| 7 | SV | Shifter overflow | SV = 1 |
| 8 | SZ | Shifter zero | SZ = 1 |
| 9 | FLAG0_IN | Flag 0 input | FI0 = 1 |
| 10 | FLAG1_IN | Flag 1 input | FI1 = 1 |
| 11 | FLAG2_IN | Flag 2 input | FI2 = 1 |
| 12 | FLAG3_IN | Flag 3 input | FI3 = 1 |
| 13 | TF | Bit test flag | BTF = 1 |
| 14 | BM | Bus master | (blank in table) |
| 15 | LCE (DO UNTIL term) / NOT LCE (IF cond) | Loop counter expired / not expired | CURLCNTR = 1 / CURLCNTR != 1 |
| 16 | NE | ALU not equal to zero | AZ = 0 |
| 17 | GE | ALU greater than or equal zero | Note 3 |
| 18 | GT | ALU greater than zero | Note 4 |
| 19 | NOT AC | Not ALU carry | AC = 0 |
| 20 | NOT AV | Not ALU overflow | AV = 0 |
| 21 | NOT MV | Not multiplier overflow | MV = 0 |
| 22 | NOT MS | Not multiplier sign | MN = 0 |
| 23 | NOT SV | Not shifter overflow | SV = 0 |
| 24 | NOT SZ | Not shifter zero | SZ = 0 |
| 25 | NOT FLAG0_IN | Not Flag 0 input | FI0 = 0 |
| 26 | NOT FLAG1_IN | Not Flag 1 input | FI1 = 0 |
| 27 | NOT FLAG2_IN | Not Flag 2 input | FI2 = 0 |
| 28 | NOT FLAG3_IN | Not Flag 3 input | FI3 = 0 |
| 29 | NOT TF | Not bit test flag | BTF = 0 |
| 30 | NBM | Not bus master | (blank in table) |
| 31 | FOREVER (DO UNTIL) / TRUE (IF) | Always false (DO UNTIL) / Always true (IF) | always |

- The table says "Bits 16-30 are the complements of bits 0-14".
- Code 15 is printed as LCE when it is a DO UNTIL termination and as NOT LCE when it is an IF
  condition. Code 31 is FOREVER as a termination and TRUE as a condition.
- When no condition is written, COND = TRUE (stated on each conditional opcode page).
- Notes 1-4 (p80) give LT/LE/GE/GT in terms of AF, AN, AV, ALUSAT, AZ. Some terms carry overbars
  in the image, so they are not reproduced here. See p80 if the exact flag logic is needed (it is
  not needed for disassembly).

---

## 3. Opcode-notation field meanings (A.3, A-8..A-11, PDF p454-p457)

| Field | Meaning / values |
|---|---|
| A | Loop abort. 1 = pop loop and PC stacks on branch; 0 = do not pop |
| ADDR | Immediate address field |
| AI | Computation unit register: 0000 MR0F, 0001 MR1F, 0010 MR2F, 0100 MR0B, 0101 MR1B, 0110 MR2B (not used in any Appendix A diagram) |
| B | Branch type. 0 = Jump; 1 = Call |
| BOP | Bit operation: 000 Set, 001 Clear, 010 Toggle, 100 Test, 101 XOR |
| COMPUTE | Compute operation field (Appendix B) |
| COND | Status condition codes, 0-31 |
| CI | Clear interrupt. 1 = clear current interrupt; 0 = do not |
| CU | Computation unit select: 00 ALU, 01 Multiplier, 10 Shifter (not in an Appendix A diagram) |
| DATA | Immediate data field |
| DEC | Counter decrement. 0 = none, 1 = decrement (not in an Appendix A diagram) |
| DMD | Memory access direction. 0 = Read; 1 = Write |
| DMI | I register number, DAG1, 0-7 |
| DMM | M register number, DAG1, 0-7 |
| DREG | Register file location, 0-15 |
| E | ELSE clause. 0 = no ELSE; 1 = ELSE |
| FC | Flush cache. 0 = none; 1 = flush |
| G | DAG/memory select. 0 = DAG1 or Data Memory; 1 = DAG2 or Program Memory |
| INC | Counter increment. 0 = none, 1 = increment (not in an Appendix A diagram) |
| J | Jump type. 0 = non-delayed; 1 = delayed |
| LPO | Loop stack pop. 0 = none; 1 = pop |
| LPU | Loop stack push. 0 = none; 1 = push |
| LR | Loop reentry. 0 = none; 1 = loop reentry |
| NUM | Interrupt vector 0-7 (not in an Appendix A diagram) |
| OPCODE | Computation unit opcodes (Appendix B) |
| PMD | Memory access direction. 0 = Read; 1 = Write |
| PMI | I register number, DAG2, "8 - 15" |
| PMM | M register number, DAG2, "8 - 15" |
| PPO | PC stack pop. 0 = none; 1 = pop |
| PPU | PC stack push. 0 = none; 1 = push |
| RELADDR | PC-relative address field |
| SPO | Status stack pop. 0 = none; 1 = pop |
| SPU | Status stack push. 0 = none; 1 = push |
| SREG | System register code 0-15 |
| TERM | Termination condition codes 0-31 |
| U | Update, I register. 0 = pre-modify, no update; 1 = post-modify with update |
| UREG | Universal register code ("0 - 256") |
| RA, RM, RN, RS, RX, RY | Register file locations for compute operands/results, 0-15 |
| RXA / RXM / RYA / RYM | Multifunction operand registers: RXA 8-11, RXM 0-3, RYA 12-15, RYM 4-7 |

**Not defined in A.3: the single-letter `D` field** used in types 3, 4, 6, 10, 14 and 15. Their
pages only say "D selects the access type (read or write)". A.3 gives 0 = Read and 1 = Write for
DMD and PMD only. Applying that sense to `D` is an inference; the manual does not state it for `D`.

---

## 4. Instruction types

Each layout lists bit ranges from 47 down to 0. "COMPUTE (22-0)" = the 23-bit compute field defined
in Appendix B.

### Type 1: compute / dreg<->DM / dreg<->PM. A-16, PDF p462

Syntax: `compute, DM(Ia,Mb) = dreg1 | dreg1 = DM(Ia,Mb) , PM(Ic,Md) = dreg2 | dreg2 = PM(Ic,Md) ;`
(no condition)

| Bits | Field |
|---|---|
| 47-45 | 0 0 1 |
| 44 | DMD |
| 43-41 | DMI |
| 40-38 | DMM |
| 37 | PMD |
| 36-33 | DM DREG |
| 32-30 | PMI |
| 29-27 | PMM |
| 26-23 | PM DREG |
| 22-0 | COMPUTE |

- DMD and PMD select the access type (read or write).
- The I registers are post-modified and updated by the M registers. Pre-modify is not supported.
- COMPUTE is a NOP if no compute is specified.

### Type 2: compute (conditional). A-17, PDF p463

Syntax: `IF condition compute ;`

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 0 0 0 0 1 |
| 39-38 | - |
| 37-33 | COND |
| 32-23 | - |
| 22-0 | COMPUTE |

### Type 3 (3a-3d): compute / ureg<->DM|PM, register modify. A-18/A-19, PDF p464-p465

Syntax:
- 3a `IF cond compute, DM(Ia,Mb)|PM(Ic,Md) = ureg ;`
- 3b `IF cond compute, DM(Mb,Ia)|PM(Md,Ic) = ureg ;`
- 3c `IF cond compute, ureg = DM(Ia,Mb)|PM(Ic,Md) ;`
- 3d `IF cond compute, ureg = DM(Mb,Ia)|PM(Md,Ic) ;`

| Bits | Field |
|---|---|
| 47-45 | 0 1 0 |
| 44 | U |
| 43-41 | I |
| 40-38 | M |
| 37-33 | COND |
| 32 | G |
| 31 | D |
| 30-23 | UREG (8 bits) |
| 22-0 | COMPUTE |

- (I,M) order = post-modify with update; (M,I) order = pre-modify, no update (p464). This matches
  U: 0 = pre-modify, no update; 1 = post-modify with update.
- G selects DM or PM. D selects read or write (see the note on `D` in section 3).
- Constraint (p464): the ureg may not be from the same DAG as Ia/Mb or Ic/Md.

### Type 4 (4a-4d): compute / dreg<->DM|PM, immediate modify. A-20/A-21, PDF p466-p467

Syntax: as type 3, but with `<data6>` in place of the M register and `dreg` in place of `ureg`.
(Ia,<data6>) = post-modify with update; (<data6>,Ia) = pre-modify, no update.

| Bits | Field |
|---|---|
| 47-45 | 0 1 1 |
| 44 | 0 |
| 43-41 | I |
| 40 | G |
| 39 | D |
| 38 | U |
| 37-33 | COND |
| 32-27 | DATA (6 bits) |
| 26-23 | DREG |
| 22-0 | COMPUTE |

- DATA is a 6-bit two's-complement modify value (p467).

### Type 5: compute / ureg<->ureg. A-22/A-23, PDF p468-p469

Syntax: `IF condition compute, ureg1 = ureg2 ;`

| Bits | Field |
|---|---|
| 47-45 | 0 1 1 |
| 44 | 1 |
| 43-36 | Source UREG (8 bits) |
| 35-31 | COND |
| 30-23 | Dest UREG (8 bits) |
| 22-0 | COMPUTE |

**Note: COND is at bits 35-31 here, not 37-33.**

### Type 6 (6a/6b): immediate shift / dreg<->DM|PM. A-24/A-25, PDF p470-p471

Syntax:
- 6a `IF cond shiftimm, DM(Ia,Mb)|PM(Ic,Md) = dreg ;`
- 6b `IF cond shiftimm, dreg = DM(Ia,Mb)|PM(Ic,Md) ;`
- The memory access is optional.

With data access:

| Bits | Field |
|---|---|
| 47-45 | 1 0 0 |
| 44 | 0 |
| 43-41 | I |
| 40-38 | M |
| 37-33 | COND |
| 32 | G |
| 31 | D |
| 30-27 | DATAEX (4 bits) |
| 26-23 | DREG |
| 22 | 0 |
| 21-16 | SHIFTOP (6 bits) |
| 15-8 | DATA (8 bits) |
| 7-4 | RN |
| 3-0 | RX |

Without data access:

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 0 0 0 1 0 |
| 39-38 | - |
| 37-33 | COND |
| 32-31 | - |
| 30-27 | DATAEX |
| 26-23 | - |
| 22 | 0 |
| 21-16 | SHIFTOP |
| 15-8 | DATA |
| 7-4 | RN |
| 3-0 | RX |

- DATA is an 8-bit immediate shift value.
- For shifter operations that need two 6-bit values (a shift value and a length), DATAEX supplies
  4 MSBs on top of DATA to form a 12-bit immediate: {DATAEX, DATA}. The 6 LSBs are the shift
  value and the 6 MSBs are the length.
- I is post-modified and updated by M.
- The SHIFTOP codes are in Appendix B (not read).
- The function text says the X operand and the result are register-file locations (RX and RN).
- p471's prose ends with the standard "COMPUTE field" sentence, but this diagram has no COMPUTE
  field: bits 22-0 hold the shift fields shown above.

### Type 7: compute / modify. A-26, PDF p472

Syntax: `IF condition compute, MODIFY (Ia,Mb)|(Ic,Md) ;`

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 0 0 1 0 0 |
| 39 | - |
| 38 | G |
| 37-33 | COND |
| 32-30 | I |
| 29-27 | M |
| 26-23 | - |
| 22-0 | COMPUTE |

- G selects DAG1 or DAG2.

### Type 8: direct jump|call. A-28/A-29, PDF p474-p475

Syntax:
- `IF cond JUMP <addr24> | (PC,<reladdr24>) [(DB) (LA) (CI) (DB,LA) (DB,CI)] ;`
- `IF cond CALL <addr24> | (PC,<reladdr24>) [(DB)] ;`

Direct (absolute):

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 0 0 1 1 0 |
| 39 | B |
| 38 | A |
| 37-33 | COND |
| 32-27 | - |
| 26 | J |
| 25 | - |
| 24 | CI |
| 23-0 | ADDR (24 bits) |

PC-relative: identical, except bits 44-40 = 0 0 1 1 1 and bits 23-0 = RELADDR (24 bits).

- B: 0 = jump, 1 = call.
- J: delayed (1) or non-delayed (0).
- A: loop abort.
- CI: clear interrupt.
- "For calls, A and CI are ignored."
- ADDR is a 24-bit program memory address.
- RELADDR is a 24-bit two's-complement value added to the current PC.
- The upper diagram's bit labels end at 24 (no bit 23 in the top row); bits 23-0 are the lower box.

### Type 9: indirect jump|call / compute. A-30/A-31, PDF p476-p477

Syntax:
- `IF cond JUMP (Md,Ic) | (PC,<reladdr6>) [(DB)(LA)(CI)(DB,LA)(DB,CI)] , compute | ELSE compute ;`
- CALL takes only (DB).

Indirect:

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 0 1 0 0 0 |
| 39 | B |
| 38 | A |
| 37-33 | COND |
| 32-30 | PMI |
| 29-27 | PMM |
| 26 | J |
| 25 | E |
| 24 | CI |
| 23 | - |
| 22-0 | COMPUTE |

PC-relative: bits 44-40 = 0 1 0 0 1, and bits 32-27 = RELADDR (6 bits). Everything else is the
same, including bit 23 = -.

- RELADDR is a 6-bit two's-complement value added to the current PC.
- PMI is pre-modified by PMM but not updated (the branch target is PMI+PMM).
- E: ELSE clause present. With ELSE, the compute runs only if the condition is false.
- For calls, A and CI are ignored.

### Type 10: indirect jump or compute / dreg<->DM. A-32/A-33, PDF p478-p479

Syntax: `IF condition JUMP (Md,Ic) | (PC,<reladdr6>) , ELSE compute , DM(Ia,Mb) = dreg | dreg = DM(Ia,Mb) ;`

Indirect jump:

| Bits | Field |
|---|---|
| 47-45 | 1 1 0 |
| 44 | D |
| 43-41 | DMI |
| 40-38 | DMM |
| 37-33 | COND |
| 32-30 | PMI |
| 29-27 | PMM |
| 26-23 | DREG |
| 22-0 | COMPUTE |

PC-relative jump: bits 47-45 = 1 1 1, and bits 32-27 = RELADDR (6 bits). Everything else is the
same.

- IF and ELSE are mandatory. If the condition is true the jump executes. If false, the compute and
  the DM transfer execute in parallel.
- DB, LA and CI are not available for this jump.
- The jump I register is pre-modified, not updated. The DM access I register (DMI) is post-modified
  and updated by DMM.
- RELADDR is 6-bit two's-complement, added to the current PC.
- D = data memory access type (read or write).

### Type 11: return from subroutine|interrupt / compute. A-34/A-35, PDF p480-p481

Syntax:
- `IF cond RTS [(DB)(LR)(DB,LR)] , compute | ELSE compute ;`
- `IF cond RTI [(DB)] , compute | ELSE compute ;`

RTS:

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 0 1 0 1 0 |
| 39 | - |
| 38 | - |
| 37-33 | COND |
| 32-27 | - |
| 26 | J |
| 25 | E |
| 24 | LR |
| 23 | - |
| 22-0 | COMPUTE |

RTI: bits 44-40 = 0 1 0 1 1, bit 24 = - (no LR), and the rest as RTS.

- J: delayed or non-delayed. E: ELSE clause. LR: loop reentry modifier.

### Type 12: do until counter expired (LCNTR load). A-36/A-37, PDF p482-p483

Syntax: `LCNTR = <data16> | ureg , DO <addr24> | (<PC, reladdr24>) UNTIL LCE ;`

Immediate counter load:

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 0 1 1 0 0 |
| 39-24 | DATA (16 bits) |
| 23-0 | RELADDR (24 bits) |

Counter load from a ureg:

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 0 1 1 0 1 |
| 39-32 | UREG (8 bits) |
| 31-24 | - |
| 23-0 | RELADDR (24 bits) |

- RELADDR is the end-of-loop address relative to the DO instruction's address. The assembler turns
  an absolute address into this relative form, so only the relative form is encoded.
- The function text (p482) calls the PC-relative end address "24-bit twos-complement".
- LCNTR is loaded with the 16-bit DATA or with the UREG contents.

### Type 13: do until (termination). A-38, PDF p484

Syntax: `DO <addr24> | (PC,<reladdr24>) UNTIL termination ;`

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 0 1 1 1 0 |
| 39-38 | - |
| 37-33 | TERM |
| 32-24 | - |
| 23-0 | RELADDR (24 bits) |

- The diagram is captioned "(relative addressing)". RELADDR is relative to the DO instruction
  address, and the assembler converts absolute addresses.
- The function text says it is 24-bit two's-complement.
- TERM uses the condition codes in section 2.

### Type 14 (14a/14b): ureg<->DM|PM, direct addressing. A-40, PDF p486

Syntax:
- 14a `DM(<addr32>)|PM(<addr24>) = ureg ;`
- 14b `ureg = DM(<addr32>)|PM(<addr24>) ;`

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-42 | 1 0 0 |
| 41 | G |
| 40 | D |
| 39-32 | UREG (8 bits) |
| 31-0 | ADDR (32 bits) |

- G = memory type (DM/PM). D = read or write. DM addresses are 32 bits and PM addresses are 24 bits.
- The manual does not say which ADDR bits are used for a 24-bit PM address.

### Type 15 (15a/15b): ureg<->DM|PM, indirect addressing, immediate modifier. A-41, PDF p487

Syntax:
- 15a `DM(<data32>,Ia)|PM(<data24>,Ic) = ureg ;`
- 15b `ureg = DM(<data32>,Ia)|PM(<data24>,Ic) ;`

| Bits | Field |
|---|---|
| 47-45 | 1 0 1 |
| 44 | G |
| 43-41 | I |
| 40 | D |
| 39-32 | UREG (8 bits) |
| 31-0 | DATA (32 bits) |

- The I register is pre-modified by the immediate and not updated.
- The DM modifier is 32 bits and the PM modifier is 24 bits. No sign rule is stated.
- p487's prose also says "ADDR contains the immediate address value", but the diagram labels the
  field DATA and the prose also calls DATA the modify value. This is a manual inconsistency; the
  diagram shows a single 32-bit field.
- Constraint: the ureg may not be from the same DAG as Ia/Mb or Ic/Md.

### Type 16: immediate data -> DM|PM. A-42, PDF p488

Syntax: `DM(Ia,Mb)|PM(Ic,Md) = <data32> ;`

| Bits | Field |
|---|---|
| 47-45 | 1 0 0 |
| 44 | 1 |
| 43-41 | I |
| 40-38 | M |
| 37 | G |
| 36-32 | - |
| 31-0 | DATA (32 bits) |

- I is post-modified and updated by M.
- The data goes into the MS 32 bits of the 40-bit memory word, and the LS 8 bits are zero.
- Type 6-with-data also starts 1 0 0, but has bit 44 = 0. Type 16 has bit 44 = 1.

### Type 17: immediate data -> ureg. A-43, PDF p489

Syntax: `ureg = <data32> ;`

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 0 1 1 1 1 |
| 39-32 | UREG (8 bits) |
| 31-0 | DATA (32 bits) |

- For a 40-bit register, the data goes into the MS 32 bits and the LS 8 bits are zero.

### Type 18: system register bit manipulation. A-46/A-47, PDF p492-p493

Syntax: `BIT SET|CLR|TGL|TST|XOR sreg <data32> ;`

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 1 0 1 0 0 |
| 39-37 | BOP |
| 36 | - |
| 35-32 | SREG (4 bits) |
| 31-0 | DATA (32 bits) |

- BOP (p454): 000 SET, 001 CLR, 010 TGL (toggle), 100 TST, 101 XOR. Codes 011, 110 and 111 are not
  defined.
- TST sets BTF in ASTAT if all bits set in DATA are also set in sreg. XOR sets BTF if sreg equals
  DATA.
- SREG: see section 1.

### Type 19 (19a/19b): I register modify / bit-reverse. A-48/A-49, PDF p494-p495

Syntax:
- 19a `MODIFY (Ia,<data32>)|(Ic,<data24>) ;`
- 19b `BITREV (Ia,<data32>)|(Ic,<data24>) ;`

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 1 0 1 1 0 |
| 39 | **without bit-reverse: drawn empty (no value printed); with bit-reverse: 1** |
| 38 | G |
| 37-35 | - |
| 34-32 | I (3 bits) |
| 31-0 | DATA (32 bits) |

- G = 0: DAG1. G = 1: DAG2.
- I = 0-7 selects I0-I7 (DAG1) or I8-I15 (DAG2). This is the one place the mapping is stated
  explicitly (p495).
- DATA is the immediate modifier: 32-bit for DAG1, 24-bit for DAG2. No sign rule is stated.
- The modified value is written back. With BITREV it is bit-reversed first. No address is output.
- **AMBIGUOUS:** the MODIFY (no bit-reverse) diagram on p494 leaves bit 39 empty rather than
  printing 0. Under the A.3 rule, unspecified bits are ignored. Taken literally, bit 39 = 1 would
  then also match MODIFY, which conflicts with BITREV. The manual does not resolve this; bit 39 = 0
  for MODIFY is the natural reading but is not printed.

### Type 20: push|pop stacks / flush cache. A-50, PDF p496

Syntax: `[PUSH|POP LOOP] , [PUSH|POP STS] , [PUSH|POP PCSTK] , [FLUSH CACHE] ;`
(any combination)

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 1 0 1 1 1 |
| 39 | LPU (loop stacks push) |
| 38 | LPO (loop stacks pop) |
| 37 | SPU (status stack push) |
| 36 | SPO (status stack pop) |
| 35 | PPU (PC stack push) |
| 34 | PPO (PC stack pop) |
| 33 | FC (flush cache) |
| 32 | - |
| 31-0 | - (empty box) |

- Each bit: 1 = do it, 0 = don't.
- "Loop stacks" means the loop address and loop counter stacks (p496).

### Type 21: NOP. A-51, PDF p497

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 0 0 0 0 0 |
| 39 | 0 |
| 38-32 | - |
| 31-0 | - |

### Type 22: IDLE. A-52, PDF p498

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 0 0 0 0 0 |
| 39 | 1 |
| 38-32 | - |
| 31-0 | - |

### Type 23: IDLE16 (ADSP-21061 only). A-53, PDF p499

| Bits | Field |
|---|---|
| 47-45 | 0 0 0 |
| 44-40 | 0 0 0 0 0 |
| 39 | 1 |
| 38 | 0 |
| 37 | 1 |
| 36-32 | - |
| 31-0 | - |

**AMBIGUOUS:** IDLE (type 22) shows bits 38-32 as unspecified, which A.3 says are ignored. IDLE16
uses bits 38-37 = 0 1. Read literally, the IDLE16 pattern also matches IDLE. The manual does not
say how the decoder tells them apart. Presumably IDLE has 38-37 = 0 0, but that is not printed.

### Type 24: CJUMP / RFRAME (compiler-generated). A-54/A-55, PDF p500-p501

Syntax:
- `CJUMP function (DB) ;` performs `JUMP function (DB), R2=I6, I6=I7`
- `CJUMP (PC,<reladdr24>) (DB) ;` performs `JUMP (PC,function) (DB), R2=I6, I6=I7`
- `RFRAME ;` performs `I7=I6, I6=DM(0,I6)`

Each diagram prints all bits 47-24 as fixed values, in 4-bit groups.

CJUMP, direct branch (p500):

| Bits | Value |
|---|---|
| 47-44 | 0 0 0 1 |
| 43-40 | 1 0 0 0 |
| 39-36 | 0 0 0 0 |
| 35-32 | 0 1 0 0 |
| 31-28 | 0 0 0 0 |
| 27-24 | 0 0 0 0 |
| 23-0 | ADDR (24-bit program memory address of "function") |

So bits 47-45 = 000 and bits 44-40 = 11000.

CJUMP, PC-relative branch (p500):

| Bits | Value |
|---|---|
| 47-44 | 0 0 0 1 |
| 43-40 | 1 0 0 0 |
| 39-36 | 0 1 0 0 |
| 35-32 | 0 1 0 0 |
| 31-28 | 0 0 0 0 |
| 27-24 | 0 0 0 0 |
| 23-0 | RELADDR (24-bit two's-complement, added to current PC) |

So this form differs from the direct form only in bit 38 = 1.

RFRAME (p501):

| Bits | Value |
|---|---|
| 47-44 | 0 0 0 1 |
| 43-40 | 1 0 0 1 |
| 39-24 | all 0 |
| 23-0 | all 0 (printed as six groups of 0000) |

So bits 44-40 = 11001.

The (DB) modifier makes the jump delayed. CJUMP is always written with (DB) in the syntax, and the
diagrams have no J bit.

---

## 5. Primary-opcode decode summary (derived only from the diagrams above)

| bits 47-45 | further bits | Type |
|---|---|---|
| 001 | - | 1 |
| 010 | - | 3 |
| 011 | bit44 = 0 | 4 |
| 011 | bit44 = 1 | 5 |
| 100 | bit44 = 0 | 6 (with data access) |
| 100 | bit44 = 1 | 16 |
| 101 | - | 15 |
| 110 | - | 10 (indirect jump) |
| 111 | - | 10 (PC-relative jump) |
| 000 | 44-40 = 00000, bit39 = 0 | 21 NOP |
| 000 | 44-40 = 00000, bit39 = 1 | 22 IDLE / 23 IDLE16 (38-37 = 01); see ambiguity |
| 000 | 44-40 = 00001 | 2 |
| 000 | 44-40 = 00010 | 6 (without data access) |
| 000 | 44-40 = 00100 | 7 |
| 000 | 44-40 = 00110 / 00111 | 8 direct / PC-relative |
| 000 | 44-40 = 01000 / 01001 | 9 indirect / PC-relative |
| 000 | 44-40 = 01010 / 01011 | 11 RTS / RTI |
| 000 | 44-40 = 01100 / 01101 | 12 immediate / ureg |
| 000 | 44-40 = 01110 | 13 |
| 000 | 44-40 = 01111 | 17 |
| 000 | 44-42 = 100 (44-40 = 100GD) | 14 |
| 000 | 44-40 = 10100 | 18 |
| 000 | 44-40 = 10110 | 19 (bit39: BITREV = 1) |
| 000 | 44-40 = 10111 | 20 |
| 000 | 44-40 = 11000 | 24 CJUMP (bit38 = 0 direct, 1 PC-relative) |
| 000 | 44-40 = 11001 | 24 RFRAME |

The manual shows no encoding for 000 with 44-40 = 00011, 00101 or 11010-11111.

---

## 6. Ambiguities and items not readable or not stated (summary)

1. No numeric condition table in Appendix A. The numbers come from Table 3.2, PDF p80.
2. The SREG-to-register mapping is not stated in words. The low-nibble-of-0x7_ reading is an
   inference (section 1).
3. The single-letter `D` field (types 3, 4, 6, 10, 14, 15) has no 0/1 definition in A.3. Only
   DMD/PMD are defined (0 = read, 1 = write).
4. The register mapping of 3-bit PMI/PMM fields (listed as "8 - 15") and of I/M fields with G = 1 is
   stated explicitly only for type 19.
5. Type 19 MODIFY: bit 39 is drawn empty, not 0 (p494).
6. Type 22 IDLE vs type 23 IDLE16: bits 38-37 are unspecified for IDLE (p498, p499).
7. Type 15 prose mentions an "ADDR" field, but the diagram labels the field DATA (p487).
8. A.1 says the types are numbered 1-23, but the appendix defines 24 types. No type 25 exists in
   this manual.
9. UREG range is printed as "0 - 256" (p457).
10. Type 6's prose mentions a COMPUTE field, but its diagram has none (p471).
11. No statement was found in Appendix A on how a 48-bit instruction word is stored or packed in
    memory.

All pages p447-p502 were legible. No page was unreadable.
