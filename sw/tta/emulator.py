"""Befehlsgenauer Emulator des TTA-Prozessors (ISA-Entwurf v0.1).

Führt Maschinencode aus, also genau die Worte, die auch die Hardware sieht.
Ein Move pro Takt; die Wartezeiten der QSPI-Befehlsholung sind noch nicht modelliert.
"""
from __future__ import annotations

from collections import deque
from pathlib import Path
from dataclasses import dataclass, field
from typing import Callable

from . import isa

M = isa.WORD_MASK
RX_QUEUE_LEN = 8


def s16(v: int) -> int:
    return isa.sext(v, 16)


@dataclass
class Event:
    cycle: int
    kind: str   # "out", "tx", "warn"
    value: int | str


@dataclass
class TTA:
    program: list[int]
    data: list[int] = field(default_factory=list)
    in_pins: int | Callable[[int], int] = 0  # Wert oder Funktion(cycle) -> Wert
    uart_timing: bool = True                 # TX belegt 10*(DIV+1) Takte

    def __post_init__(self):
        self.prog = list(self.program) + [0] * (0x10000 - len(self.program))
        self.mem = list(self.data) + [0] * (0x10000 - len(self.data))
        self.reset()

    def reset(self):
        self.pc = 0
        self.regs = [0] * isa.NUM_REGS
        self.alu_a = self.alu_r = 0
        self.flag = 0
        self.lsu_addr = self.lsu_r = 0
        self.out = 0
        self.ra = 0
        self.immh = 0
        self.immh_valid = False
        self.uart_div = 0
        self.tx_busy_until = 0
        self.rx_queue: deque[int] = deque()
        self.rx_pending: deque[int] = deque()
        self.rx_next = 0
        self.cycle = 0
        self.halted = False
        self.events: list[Event] = []
        self.on_out: Callable[[int], None] | None = None
        self.on_tx: Callable[[int], None] | None = None
        self.trace: Callable[[str], None] | None = None

    # --- Peripherie ---------------------------------------------------
    @property
    def byte_cycles(self) -> int:
        return 10 * (self.uart_div + 1)

    def uart_send(self, data: bytes | str):
        """Bytes kommen nacheinander im Baudraten-Takt an der RX-Leitung an."""
        if isinstance(data, str):
            data = data.encode()
        if not self.rx_pending:
            self.rx_next = max(self.rx_next, self.cycle + self.byte_cycles)
        self.rx_pending.extend(data)

    def _uart_tick(self):
        while self.rx_pending and self.cycle >= self.rx_next:
            b = self.rx_pending.popleft()
            if len(self.rx_queue) < RX_QUEUE_LEN:
                self.rx_queue.append(b)
            else:
                self._warn(f"UART-RX-Queue voll, Byte {b:#04x} verloren")
            self.rx_next += self.byte_cycles

    @property
    def tx_busy(self) -> bool:
        return self.uart_timing and self.cycle < self.tx_busy_until

    @property
    def tx_text(self) -> str:
        return bytes(e.value for e in self.events if e.kind == "tx").decode("latin-1")

    @property
    def out_values(self) -> list[int]:
        return [e.value for e in self.events if e.kind == "out"]

    def _warn(self, msg: str):
        self.events.append(Event(self.cycle, "warn", f"PC {self.pc:#06x}: {msg}"))

    # --- Quellen und Ziele -------------------------------------------
    def read_src(self, src: int) -> int:
        if src < isa.NUM_REGS:
            return self.regs[src]
        name = isa.SRC_NAMES.get(src)
        if name == "UART.OF":
            return int(len(self.rx_queue) >= RX_QUEUE_LEN)
        if name == "ALU.R":
            return self.alu_r
        if name == "FLAG":
            return self.flag
        if name == "LSU.R":
            return self.lsu_r
        if name == "IN":
            v = self.in_pins(self.cycle) if callable(self.in_pins) else self.in_pins
            return v & 0x7F
        if name == "PC.RA":
            return self.ra
        if name == "ZERO":
            return 0
        if name == "UART.RX":
            if not self.rx_queue:
                self._warn("UART.RX gelesen, aber Queue leer (liefert 0)")
                return 0
            return self.rx_queue.popleft()
        if name == "UART.STAT":
            return int(self.tx_busy) | (int(bool(self.rx_queue)) << 1)
        self._warn(f"unbelegter Quellport {src} gelesen (liefert 0)")
        return 0

    def write_dst(self, dst: int, v: int) -> int:
        """Schreibt v auf einen Zielport und liefert den nächsten PC."""
        v &= M
        nxt = (self.pc + 1) & M
        if dst < isa.NUM_REGS:
            self.regs[dst] = v
            return nxt
        name = isa.DST_NAMES.get(dst)
        a, b = self.alu_a, v
        if name == "ALU.A":
            self.alu_a = v
        elif name == "ALU.ADD":
            self.alu_r = (a + b) & M
        elif name == "ALU.SUB":
            self.alu_r = (a - b) & M
        elif name == "ALU.AND":
            self.alu_r = a & b
        elif name == "ALU.OR":
            self.alu_r = a | b
        elif name == "ALU.XOR":
            self.alu_r = a ^ b
        elif name == "ALU.SHL":
            self.alu_r = (a << (b & 15)) & M
        elif name == "ALU.SHR":
            self.alu_r = a >> (b & 15)
        elif name == "CMP.EQ":
            self.flag = int(a == b)
        elif name == "CMP.LT":
            self.flag = int(s16(a) < s16(b))
        elif name == "CMP.LTU":
            self.flag = int(a < b)
        elif name == "LSU.ADDR":
            self.lsu_addr = v
        elif name == "LSU.LD":
            self.lsu_r = self.mem[v]
        elif name == "LSU.ST":
            self.mem[self.lsu_addr] = v
        elif name == "OUT":
            self.out = v & 0x7F
            self.events.append(Event(self.cycle, "out", self.out))
            if self.on_out:
                self.on_out(self.out)
        elif name == "PC.JMP":
            return v
        elif name == "PC.JR":
            return (self.pc + v) & M
        elif name == "PC.JT":
            return (self.pc + v) & M if self.flag else nxt
        elif name == "PC.JF":
            return (self.pc + v) & M if not self.flag else nxt
        elif name == "PC.CALL":
            self.ra = nxt
            return (self.pc + v) & M
        elif name == "UART.TX":
            if self.tx_busy:
                self._warn(f"UART.TX beschrieben, obwohl noch beschäftigt (Byte {v & 0xFF:#04x} verloren)")
            else:
                self.tx_busy_until = self.cycle + 1 + self.byte_cycles
                self.events.append(Event(self.cycle, "tx", v & 0xFF))
                if self.on_tx:
                    self.on_tx(v & 0xFF)
        elif name == "UART.DIV":
            self.uart_div = v
        else:
            self._warn(f"unbelegter Zielport {dst} beschrieben")
        return nxt

    # --- Ausführung ---------------------------------------------------
    def step(self) -> None:
        if self.halted:
            return
        self._uart_tick()
        pc = self.pc
        word = self.prog[pc]
        f = isa.decode(word)
        executed = True
        combined = None
        if f["kind"] == "i":
            if f["dst"] == isa.DST_PORTS["IMMH"]:
                self.immh, self.immh_valid = f["imm"] & 0x3F, True
                nxt = (pc + 1) & M
            else:
                if self.immh_valid:
                    v = (self.immh << 10) | f["imm"]
                    self.immh_valid = False
                    combined = f"#{v:#06x} -> {isa.DST_NAMES.get(f['dst'], f['dst'])}"
                else:
                    v = isa.sext(f["imm"], 10) & M
                nxt = self.write_dst(f["dst"], v)
        else:
            self.immh_valid = False  # ein r-Move lässt das Präfix verfallen
            if f["reserved"]:
                self._warn("reserviertes Bit 14 gesetzt")
            if f["guard"] is not None and self.flag != f["guard"]:
                executed = False
                nxt = (pc + 1) & M
            else:
                nxt = self.write_dst(f["dst"], self.read_src(f["src"]))
        if self.trace:
            mark = "" if executed else "   (Guard: übersprungen)"
            self.trace(f"{self.cycle:>8}  {pc:04x}  {word:04x}  {combined or isa.disassemble(word):<24}{mark}")
        # Sprung auf sich selbst mit Konstante = Endlosschleife = halt
        if nxt == pc and f["kind"] == "i":
            self.halted = True
        self.pc = nxt
        self.cycle += 1

    def run(self, max_cycles: int = 1_000_000) -> int:
        """Läuft bis halt oder max_cycles; liefert die Zahl der Takte."""
        start = self.cycle
        while not self.halted and self.cycle - start < max_cycles:
            self.step()
        return self.cycle - start

    def state(self) -> str:
        regs = "  ".join(f"R{i}={v:#06x}" for i, v in enumerate(self.regs))
        return (f"PC={self.pc:#06x}  Takte={self.cycle}  {'(halt)' if self.halted else ''}\n"
                f"{regs}\n"
                f"ALU.A={self.alu_a:#06x}  ALU.R={self.alu_r:#06x}  FLAG={self.flag}  "
                f"LSU.ADDR={self.lsu_addr:#06x}  LSU.R={self.lsu_r:#06x}  PC.RA={self.ra:#06x}  "
                f"OUT={self.out:#04x}")


def read_hex(path: str | Path) -> list[int]:
    """Liest eine .hex/.dhex-Datei (ein Wort pro Zeile, $readmemh-Format)."""
    words = []
    for line in Path(path).read_text().splitlines():
        line = line.split("//")[0].strip()
        if line and not line.startswith("@"):
            words += [int(t, 16) for t in line.split()]
    return words


def read_bin(path: str | Path) -> list[int]:
    raw = Path(path).read_bytes()
    if len(raw) % 2:
        raise ValueError(f"{path}: ungerade Länge, keine 16-Bit-Worte")
    return [int.from_bytes(raw[i:i + 2], "big") for i in range(0, len(raw), 2)]


def load_image(program: str | Path, data: str | Path | None = None) -> tuple[list[int], list[int]]:
    """Lädt Programm (.hex/.bin) und Datenspeicher (.dhex) aus den Ausgabedateien des Assemblers."""
    program = Path(program)
    if program.suffix == ".bin":
        prog = read_bin(program)
    elif program.suffix == ".hex":
        prog = read_hex(program)
    else:
        raise ValueError(f"{program}: erwartet .hex oder .bin")
    if data is None and program.with_suffix(".dhex").exists():
        data = program.with_suffix(".dhex")
    return prog, (read_hex(data) if data else [])
