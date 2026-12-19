# SPDX-License-Identifier: Apache-2.0
"""cocotb-Tests: Verilog-Kern (tta_soc mit Block-RAM) gegen den Python-Emulator.

Gestartet über test_runner.py, das die Testbench für mehrere Speicherlatenzen baut.
Bei Latenz 1/1 läuft der Kern einen Move pro Takt und wird Befehl für Befehl mit
dem Emulator verglichen, sonst nach jedem Befehl der Architekturzustand ohne Zeitbezug.
"""
import os
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, with_timeout

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sw"))

from tta import isa  # noqa: E402
from tta.assembler import assemble  # noqa: E402
from tta.emulator import TTA  # noqa: E402

EXAMPLES = ROOT / "sw" / "examples"
TT_TOP = os.environ.get("TTA_TOP") == "tt"   # Tiny-Tapeout-Top mit SPI-Flash und -PSRAM
IMEM_LAT, DMEM_LAT = (int(x) for x in os.environ.get("TTA_LAT", "1,1").split(","))
FAST = IMEM_LAT == 1 and DMEM_LAT == 1 and not TT_TOP   # ein Move pro Takt, zeitgenau wie der Emulator
CLK_NS = 20 if TT_TOP else 10
REGS = ("r0", "r1", "r2", "r3", "r4", "r5")


# --- Hilfen -------------------------------------------------------------------
class Soc:
    def __init__(self, dut):
        self.dut = dut
        self.loaded = {"imem": 0, "dmem": 0}
        cocotb.start_soon(Clock(dut.clk, CLK_NS, unit="ns").start())
        if TT_TOP:
            self.mems = {"imem": dut.flash.mem, "dmem": dut.psram.mem}
        else:
            self.mems = {"imem": dut.soc.imem.mem, "dmem": dut.soc.dmem.mem}

    async def load(self, prog, data=(), in_pins=0):
        """Speicher beschreiben (während Reset) und den Kern starten."""
        dut = self.dut
        dut.rst_n.value = 0
        dut.uart_rx.value = 1
        dut.in_pins.value = in_pins & 0x7F
        await ClockCycles(dut.clk, 2)
        for name, words in (("imem", prog), ("dmem", data)):
            mem = self.mems[name]
            n = max(len(words), self.loaded[name])
            for i in range(n):
                mem[i].value = words[i] if i < len(words) else 0
            self.loaded[name] = len(words)
        await ClockCycles(dut.clk, 3)   # IN-Synchronisierer füllen
        await FallingEdge(dut.clk)
        dut.rst_n.value = 1

    def state(self):
        d = self.dut
        return {
            "pc": int(d.pc.value),
            **{f"R{i}": int(getattr(d, r).value) for i, r in enumerate(REGS)},
            "ALU.A": int(d.alu_a.value), "ALU.R": int(d.alu_r.value),
            "FLAG": int(d.flag.value), "LSU.R": int(d.lsu_r.value),
            "LSU.ADDR": int(d.lsu_addr.value), "PC.RA": int(d.ra.value),
            "OUT": int(d.out_pins.value),
        }

    def mem(self, a, b):
        m = self.mems["dmem"]
        return [int(m[i].value) for i in range(a, b)]


def emu_state(e: TTA):
    return {
        "pc": e.pc, **{f"R{i}": v for i, v in enumerate(e.regs)},
        "ALU.A": e.alu_a, "ALU.R": e.alu_r, "FLAG": e.flag, "LSU.R": e.lsu_r,
        "LSU.ADDR": e.lsu_addr, "PC.RA": e.ra, "OUT": e.out,
    }


def diff(hw, ref):
    return {k: (f"hw={hw[k]:#06x}", f"emu={ref[k]:#06x}") for k in ref if hw[k] != ref[k]}


async def lockstep(soc: Soc, emu: TTA, max_moves=200_000, timing=FAST):
    """Vor jedem ausgeführten Befehl Hardware und Emulator vergleichen.

    timing=True verlangt zusätzlich einen Move pro Takt (nur bei Latenz 1/1)."""
    dut = soc.dut
    moves = 0
    while not emu.halted and moves < max_moves:
        await FallingEdge(dut.clk)
        if not int(dut.exec.value):
            assert not (timing and moves > 0), f"Kern hat bei Befehl {moves} angehalten"
            # bis zum nächsten ausgeführten Befehl warten (langsamer Speicher)
            await with_timeout(RisingEdge(dut.exec), 2_000_000, "ns")
            await FallingEdge(dut.clk)
            if not int(dut.exec.value):
                continue
        hw, ref = soc.state(), emu_state(emu)
        assert hw == ref, f"Abweichung vor Befehl {moves} (PC {ref['pc']:#06x}): {diff(hw, ref)}"
        emu.step()
        moves += 1
    if TT_TOP:
        assert int(dut.bus_errors.value) == 0, "SPI-Bus verletzt"
        assert int(dut.flash.errors.value) == 0 and int(dut.psram.errors.value) == 0
    return moves


async def run_to_halt(soc: Soc, max_cycles=2_000_000):
    dut = soc.dut
    for _ in range(max_cycles // 1000):
        if int(dut.halted.value):
            return
        await ClockCycles(dut.clk, 1000)
    raise AssertionError("kein halt")


async def uart_send(dut, data: bytes, bit_cycles: int, gap=0):
    for b in data:
        frame = [0] + [(b >> i) & 1 for i in range(8)] + [1]
        for bit in frame:
            dut.uart_rx.value = bit
            await ClockCycles(dut.clk, bit_cycles)
        if gap:
            await ClockCycles(dut.clk, gap)


async def uart_monitor(dut, out: bytearray):
    """Bytes am TX-Pin mitschneiden (Bitdauer aus UART.DIV)."""
    while True:
        await FallingEdge(dut.uart_tx)
        bit = int(dut.uart_div.value) + 1
        await ClockCycles(dut.clk, bit // 2)
        assert int(dut.uart_tx.value) == 0, "Startbit zu kurz"
        b = 0
        for i in range(8):
            await ClockCycles(dut.clk, bit)
            b |= int(dut.uart_tx.value) << i
        await ClockCycles(dut.clk, bit)
        assert int(dut.uart_tx.value) == 1, "Stopbit fehlt"
        out.append(b)


def build(src: str):
    r = assemble(src)
    return r.text, r.data


def example(name: str):
    return build((EXAMPLES / f"{name}.s").read_text())


# --- Beispielprogramme --------------------------------------------------------
@cocotb.test()
async def test_counter(dut):
    soc = Soc(dut)
    prog, data = example("counter")
    await soc.load(prog, data)
    emu = TTA(prog, data)
    await lockstep(soc, emu, max_moves=300)
    assert emu.out_values[:12] == [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0, 1]


@cocotb.test()
async def test_double(dut):
    soc = Soc(dut)
    prog, data = example("double")
    await soc.load(prog, data)
    await lockstep(soc, TTA(prog, data))


@cocotb.test()
async def test_sum(dut):
    soc = Soc(dut)
    prog, data = example("sum")
    await soc.load(prog, data)
    emu = TTA(prog, data)
    await lockstep(soc, emu)
    await ClockCycles(dut.clk, DMEM_LAT + 2)
    assert soc.mem(0, 16) == emu.mem[:16]


@cocotb.test()
async def test_hello(dut):
    soc = Soc(dut)
    prog, data = example("hello")
    tx = bytearray()
    await soc.load(prog, data)
    cocotb.start_soon(uart_monitor(dut, tx))
    emu = TTA(prog, data, uart_timing=FAST)
    if FAST:
        await lockstep(soc, emu)      # inklusive Warteschleifen auf TX
    else:
        emu.run()
        await run_to_halt(soc)
    await ClockCycles(dut.clk, 10 * 434 + 50)
    assert tx.decode() == "Hallo, TTA!\n" == emu.tx_text


@cocotb.test()
async def test_echo(dut):
    soc = Soc(dut)
    prog, data = example("echo")
    tx = bytearray()
    await soc.load(prog, data)
    cocotb.start_soon(uart_monitor(dut, tx))
    await ClockCycles(dut.clk, 100)
    await uart_send(dut, b"Hallo.", 434)
    await run_to_halt(soc)
    await ClockCycles(dut.clk, 10 * 434 + 50)
    assert tx == b"Hallo."
    assert soc.state()["R1"] == ord(".")


# --- Gezielte Tests -----------------------------------------------------------
@cocotb.test()
async def test_guard_immh_jumps(dut):
    src = """
.func main
        #0x04   -> IMMH
        #0x234  -> R1          ; R1 = 0x1234
        #0x3f   -> IMMH
        #-1     -> R2          ; R2 = 0xffff
        #0x3f   -> IMMH
        ZERO    -> R3          ; r-Move verwirft das Präfix
        #-2     -> R3          ; R3 = 0xfffe (vorzeichenerweitert)
        #1      -> IMMH
        #2      -> IMMH        ; zweites Präfix überschreibt das erste
        #0      -> R4          ; R4 = 0x0800
        R1      -> ALU.A
        R1      -> CMP.EQ      ; FLAG = 1
        ?1 R1   -> R5
        ?0 R2   -> R5          ; übersprungen
        #2      -> IMMH
        ?0 R2   -> R0          ; übersprungen, verwirft aber IMMH
        #5      -> R0          ; R0 = 5
        skip1   -> PC.JT
        #99     -> OUT         ; nie
skip1:  #0      -> CMP.EQ      ; FLAG = 0 (R1 != 0)
        skip2   -> PC.JF
        #98     -> OUT         ; nie
skip2:  sub     -> PC.CALL
        far     -> PC.JMP
sub:    #7      -> OUT
        PC.RA   -> PC.JMP
far:    PC.RA   -> R2
        halt
.endfunc
"""
    soc = Soc(dut)
    prog, data = build(src)
    await soc.load(prog, data)
    emu = TTA(prog, data)
    await lockstep(soc, emu)
    s = soc.state()
    assert (s["R0"], s["R1"], s["R3"], s["R4"], s["R5"], s["OUT"]) == (5, 0x1234, 0xFFFE, 0x0800, 0x1234, 7)
    assert emu.out_values == [7]


@cocotb.test()
async def test_alu_edge_values(dut):
    vals = [0, 1, 2, 0x7FFF, 0x8000, 0x8001, 0xFFFF, 0x1234, 0xFFFE, 15, 16]
    ops = ["ALU.ADD", "ALU.SUB", "ALU.AND", "ALU.OR", "ALU.XOR", "ALU.SHL", "ALU.SHR",
           "CMP.EQ", "CMP.LT", "CMP.LTU"]
    prog = []

    def load(dst, v):
        prog.append(isa.encode_i(isa.DST_PORTS["IMMH"], v >> 10))
        prog.append(isa.encode_i(dst, v & 0x3FF))

    for a in vals:
        for b in vals:
            load(isa.DST_PORTS["ALU.A"], a)
            load(isa.DST_PORTS["R1"], b)
            for op in ops:
                prog.append(isa.encode_r(isa.SRC_PORTS["R1"], isa.DST_PORTS[op]))
                prog.append(isa.encode_r(isa.SRC_PORTS["ALU.R"], isa.DST_PORTS["R2"]))
                prog.append(isa.encode_r(isa.SRC_PORTS["FLAG"], isa.DST_PORTS["R3"]))
    prog.append(isa.encode_i(isa.DST_PORTS["PC.JR"], 0))   # halt
    soc = Soc(dut)
    await soc.load(prog)
    await lockstep(soc, TTA(prog))


@cocotb.test()
async def test_in_pins(dut):
    src = """
.func main
        IN      -> OUT
        IN      -> R0
        halt
.endfunc
"""
    soc = Soc(dut)
    prog, data = build(src)
    await soc.load(prog, data, in_pins=0x55)
    await lockstep(soc, TTA(prog, data, in_pins=0x55))
    assert soc.state()["OUT"] == 0x55


@cocotb.test()
async def test_uart_rx_queue_overflow(dut):
    """10 Bytes kommen an, die Queue behält die ersten 8, UART.OF meldet voll.

    Das Programm wartet auf IN = 1, damit alle Bytes da sind, bevor es liest."""
    lines = [".func main", "        #9 -> UART.DIV          ; 10 Takte pro Bit",
             "wait:   IN -> ALU.A", "        #1 -> CMP.EQ", "        wait -> PC.JF",
             "        #0 -> LSU.ADDR", "        UART.OF -> LSU.ST"]
    for k in range(1, 10):
        lines += [f"        #{k} -> LSU.ADDR", "        UART.RX -> LSU.ST"]
    lines += ["        #10 -> LSU.ADDR", "        UART.STAT -> LSU.ST",
              "        #11 -> LSU.ADDR", "        UART.OF -> LSU.ST", "        halt", ".endfunc"]
    soc = Soc(dut)
    prog, data = build("\n".join(lines))
    await soc.load(prog, data)
    while int(dut.uart_div.value) != 9:       # warten, bis UART.DIV gesetzt ist
        await ClockCycles(dut.clk, 10)
    msg = bytes(range(0x41, 0x4B))   # "ABCDEFGHIJ"
    await uart_send(dut, msg, 10)
    dut.in_pins.value = 1
    await run_to_halt(soc)
    await ClockCycles(dut.clk, DMEM_LAT + 2)
    # OF = 1, dann 8 Bytes, dann liefert die leere Queue 0; danach STAT = 0 und OF = 0
    assert soc.mem(0, 12) == [1] + list(msg[:8]) + [0, 0, 0]


# --- Zufallsprogramme ---------------------------------------------------------
DSTS = ["R0", "R1", "R2", "R3", "R4", "R5", "ALU.A", "ALU.ADD", "ALU.SUB", "ALU.AND",
        "ALU.OR", "ALU.XOR", "ALU.SHL", "ALU.SHR", "CMP.EQ", "CMP.LT", "CMP.LTU",
        "LSU.ADDR", "LSU.LD", "LSU.ST", "OUT"]
SRCS = ["R0", "R1", "R2", "R3", "R4", "R5", "ALU.R", "FLAG", "LSU.R", "IN", "PC.RA",
        "ZERO", "UART.STAT", "UART.OF"]


def random_program(rng: random.Random, n: int) -> list[int]:
    prog = []
    while len(prog) < n:
        k = rng.random()
        dst = isa.DST_PORTS[rng.choice(DSTS)]
        if k < 0.08:
            prog.append(isa.encode_i(isa.DST_PORTS["IMMH"], rng.randrange(64)))
            prog.append(isa.encode_i(dst, rng.randrange(1024)))
        elif k < 0.35:
            prog.append(isa.encode_i(dst, rng.randrange(1024)))
        elif k < 0.42:   # kurzer Sprung nach vorn, bedingt oder per Guard
            port = rng.choice(["PC.JT", "PC.JF", "PC.JR"])
            prog.append(isa.encode_i(isa.DST_PORTS[port], rng.randrange(1, 4)))
        elif k < 0.45:
            prog.append(isa.encode_i(isa.DST_PORTS["PC.CALL"], 1))
        else:
            guard = rng.choice([None, None, 0, 1])
            prog.append(isa.encode_r(isa.SRC_PORTS[rng.choice(SRCS)], dst, guard))
    prog += [isa.encode_i(isa.DST_PORTS["PC.JR"], 0)] * 4   # halt, auch nach Sprüngen
    return prog


@cocotb.test()
async def test_random_programs(dut):
    rng = random.Random(int(os.environ.get("TTA_SEED", "1")))
    soc = Soc(dut)
    for _ in range(int(os.environ.get("TTA_RANDOM_N", "25"))):
        prog = random_program(rng, 300)
        data = [rng.randrange(0x10000) for _ in range(64)]
        pins = rng.randrange(128)
        await soc.load(prog, data, in_pins=pins)
        emu = TTA(prog, data, in_pins=pins)
        await lockstep(soc, emu)
        await ClockCycles(dut.clk, DMEM_LAT + 2)
        touched = sorted({a for a in range(0x10000) if emu.mem[a]} | set(range(64)))
        hw_mem = [int(soc.mems["dmem"][a].value) for a in touched]
        assert hw_mem == [emu.mem[a] for a in touched], "Datenspeicher weicht ab"
        # Datenspeicher für den nächsten Durchlauf wieder auf 0
        for a in touched:
            soc.mems["dmem"][a].value = 0
