"""ISA-Definition des TTA-Prozessors (ISA-Entwurf v0.1).

Einzige Quelle für Portnummern und Befehlskodierung. Assembler, Emulator und
später der Compiler importieren alles von hier.
"""

WORD_MASK = 0xFFFF
NUM_REGS = 6

# Zielports (DST). i-Moves erreichen nur 0..31.
DST_PORTS = {
    **{f"R{i}": i for i in range(NUM_REGS)},
    "ALU.A": 8,
    "ALU.ADD": 9,
    "ALU.SUB": 10,
    "ALU.AND": 11,
    "ALU.OR": 12,
    "ALU.XOR": 13,
    "ALU.SHL": 14,
    "ALU.SHR": 15,
    "CMP.EQ": 16,
    "CMP.LT": 17,
    "CMP.LTU": 18,
    "LSU.ADDR": 19,
    "LSU.LD": 20,
    "LSU.ST": 21,
    "OUT": 22,
    "PC.JMP": 23,
    "PC.JR": 24,
    "PC.JT": 25,
    "PC.JF": 26,
    "PC.CALL": 27,
    "IMMH": 28,
    "UART.TX": 29,
    "UART.DIV": 30,
}

# Quellports (SRC)
SRC_PORTS = {
    **{f"R{i}": i for i in range(NUM_REGS)},
    "UART.OF": 6,
    "ALU.R": 8,
    "FLAG": 9,
    "LSU.R": 10,
    "IN": 11,
    "PC.RA": 12,
    "ZERO": 13,
    "UART.RX": 14,
    "UART.STAT": 15,
}

DST_NAMES = {v: k for k, v in DST_PORTS.items()}
SRC_NAMES = {v: k for k, v in SRC_PORTS.items()}

# Sprungports, deren Wert ein Offset relativ zur Adresse des Sprungbefehls ist.
REL_JUMP_PORTS = {"PC.JR", "PC.JT", "PC.JF", "PC.CALL"}
ABS_JUMP_PORTS = {"PC.JMP"}

IMM_MIN, IMM_MAX = -512, 511
IMMH_BITS = 6

PORT_NAMES = set(DST_PORTS) | set(SRC_PORTS)


def encode_r(src: int, dst: int, guard: int | None = None) -> int:
    """r-Move: Bit15=0, Bit14=0, Bit13=G, Bit12=V, SRC[11:6], DST[5:0]."""
    assert 0 <= src < 64 and 0 <= dst < 64
    word = (src << 6) | dst
    if guard is not None:
        word |= (1 << 13) | ((guard & 1) << 12)
    return word


def encode_i(dst: int, imm10: int) -> int:
    """i-Move: Bit15=1, DST[14:10], IMM[9:0]."""
    assert 0 <= dst < 32
    return 0x8000 | (dst << 10) | (imm10 & 0x3FF)


def decode(word: int) -> dict:
    """Zerlegt ein Befehlswort in seine Felder."""
    if word & 0x8000:
        return {"kind": "i", "dst": (word >> 10) & 0x1F, "imm": word & 0x3FF}
    guard = None
    if word & (1 << 13):
        guard = (word >> 12) & 1
    return {"kind": "r", "src": (word >> 6) & 0x3F, "dst": word & 0x3F,
            "guard": guard, "reserved": (word >> 14) & 1}


def sext(value: int, bits: int) -> int:
    value &= (1 << bits) - 1
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def disassemble(word: int) -> str:
    f = decode(word)
    if f["kind"] == "i":
        dst = DST_NAMES.get(f["dst"], f"DST[{f['dst']}]")
        return f"#{sext(f['imm'], 10)} -> {dst}"
    src = SRC_NAMES.get(f["src"], f"SRC[{f['src']}]")
    dst = DST_NAMES.get(f["dst"], f"DST[{f['dst']}]")
    g = "" if f["guard"] is None else f"?{f['guard']} "
    return f"{g}{src} -> {dst}"
