<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

**TriggerHappy** is a 16-bit processor with a **transport-triggered architecture (TTA)**. It has exactly one instruction:
*move*. Every 16-bit instruction copies a value from a source port to a destination port. Writing to a
*trigger port* of a function unit starts its operation, e.g. `R0 -> ALU.A` followed by `#1 -> ALU.ADD`
computes `ALU.R = R0 + 1`.

Instruction formats:

| Bits | r-move (bit 15 = 0) | i-move (bit 15 = 1) |
| --- | --- | --- |
| 15 | 0 | 1 |
| 14 | reserved (0) | DST[4:0] in bits 14..10 |
| 13..12 | guard G, value V: if G = 1 the move only executes when FLAG = V | |
| 11..6 | SRC (source port) | IMM[9:0] in bits 9..0, sign-extended |
| 5..0 | DST (destination port) | |

A move to `IMMH` stores 6 bits that the next i-move uses as the upper bits, so any 16-bit constant takes two moves.

Function units on the transport bus:

- **Registers** R0–R5 (16 bit)
- **ALU**: operand `ALU.A`, triggers `ADD SUB AND OR XOR SHL SHR`, result `ALU.R`
- **Compare**: triggers `CMP.EQ CMP.LT CMP.LTU` set the 1-bit `FLAG`
- **Load/store unit**: `LSU.ADDR`, `LSU.LD` (address → `LSU.R`), `LSU.ST` (data → memory)
- **Jump unit**: `PC.JMP` (absolute), `PC.JR`, `PC.JT`, `PC.JF` (relative, conditional on FLAG), `PC.CALL` (return address in `PC.RA`)
- **IO**: `OUT` drives 7 output pins, `IN` reads 7 input pins
- **UART** (8N1): `UART.TX`, `UART.DIV` (baud = clock / (DIV + 1)), `UART.RX` with an 8-byte receive queue, `UART.STAT`, `UART.OF`

The core executes one move per clock when memory answers in one cycle and stalls while waiting for slower memory.
Program and data memory live on the Tiny Tapeout QSPI Pmod (flash on CS0 for the program, PSRAM on CS1 for data).

**Status:** the core is verified in simulation against a Python reference emulator and runs on an FPGA
(DE10-Lite) with block RAM. The QSPI memory controller is still being developed; until it is added the chip
fetches no-ops.

An assembler and the emulator are in the `sw/` folder of the repository (`python -m tta asm program.s`).

## How to test

1. Plug the QSPI Pmod into the bidirectional PMOD port and load the assembled program (`.bin`) into its flash,
   and connect a 3.3 V USB-UART adapter: adapter RX to `uo[4]` (UART TX), adapter TX to `ui[3]` (UART RX).
2. Set the clock to 25 MHz and release reset.
3. Run `sw/examples/hello.s` with `UART.DIV = 216` (115200 baud at 25 MHz; the example uses 433 for the 50 MHz FPGA board):
   it prints `Hallo, TTA!`.
4. The remaining 7 input pins are readable via the `IN` port and the 7 output pins follow the `OUT` port;
   `sw/examples/counter.s` counts 0–9 on the outputs.

## External hardware

- Tiny Tapeout QSPI Pmod (flash and PSRAM) on the bidirectional pins
- 3.3 V USB-UART adapter (or the RP2040 UART on the demo board)
