from pathlib import Path

import pytest

from tta import isa
from tta.assembler import assemble
from tta.ir import AsmError, format_program
from tta.parser import parse

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def words(src):
    return assemble(src).text


def test_encodings_from_spec():
    assert words("main: nop") == [0x0000]
    assert words("main: halt") == [0xE000]
    assert words("main: ret") == [0x0317]
    assert words("main: ?1 R0 -> R1") == [0x3001]
    assert words("main: ?0 R0 -> R1") == [0x2001]
    assert words("main: #-1 -> R2") == [0x8BFF]


def test_counter_offsets_match_isa_doc():
    res = assemble((EXAMPLES / "counter.s").read_text())
    assert isa.disassemble(res.text[7]) == "#-6 -> PC.JT"
    assert isa.disassemble(res.text[8]) == "#-8 -> PC.JR"


def test_long_constant_auto_immh():
    assert words("main: #0x1234 -> R1") == [isa.encode_i(28, 0x04), isa.encode_i(1, 0x234)]
    assert words("main: #511 -> R1") == [isa.encode_i(1, 511)]
    assert words("main: #512 -> R1") == [isa.encode_i(28, 0), isa.encode_i(1, 512)]
    assert words("main: #-513 -> R1") == [isa.encode_i(28, 0x3F), isa.encode_i(1, (-513) & 0x3FF)]


def test_manual_immh_like_isa_doc():
    w = words("main: #0x04 -> IMMH\n #0x234 -> R1")
    assert w == [isa.encode_i(28, 0x04), isa.encode_i(1, 0x234)]


def test_far_relative_jump_gets_prefix():
    src = "main: far -> PC.JR\n .org 700\nfar: halt"
    w = words(src)
    assert w[0] == isa.encode_i(28, 0)
    assert w[1] == isa.encode_i(24, 699)  # Offset ab dem zweiten Wort (Adresse 1)


def test_absolute_jump_and_expressions():
    w = words("main: target -> PC.JMP\n nop\ntarget: #(3+4)*2 -> R0\n #lo(0x0C34) -> R1\n #hi(0x0C34) -> R2")
    assert w[0] == isa.encode_i(23, 2)
    assert w[2] == isa.encode_i(0, 14)
    assert w[3] == isa.encode_i(1, 0x34)
    assert w[4] == isa.encode_i(2, 3)


def test_main_required_and_start_jump():
    with pytest.raises(AsmError, match="main"):
        assemble("start: halt")
    w = words("f: nop\nmain: halt")
    assert isa.disassemble(w[0]) == "#2 -> PC.JR"  # Startsprung
    assert w[2] == 0xE000


def test_inline_function_and_local_labels():
    src = """
.func wait inline
loop:   FLAG -> ALU.A
        ?1 ret
        loop -> PC.JR
        ret
.endfunc
.func other
loop:   ret
.endfunc
.func main
        call wait
        call wait
        call other
        halt
.endfunc
"""
    res = assemble(src)
    dis = [isa.disassemble(w) for w in res.text]
    # Startsprung, other, dann main mit zwei Kopien von wait
    assert dis[0].endswith("-> PC.JR")
    assert "other" in res.symbols and "wait" not in res.symbols
    assert dis.count("#2 -> PC.JT") == 2   # ?1 ret -> Sprung ans Ende der Kopie
    assert dis.count("#-2 -> PC.JR") == 2  # lokale Schleife je Kopie


def test_unused_functions_removed_unless_keep():
    res = assemble(".func a\n ret\n.endfunc\n.func b keep\n ret\n.endfunc\nmain: halt")
    assert "a" not in res.symbols and "b" in res.symbols


@pytest.mark.parametrize("src, msg", [
    ("main: ?1 #5 -> R0", "Guard"),
    ("main: ALU.A -> R0", "kein Quellport"),
    ("main: R0 -> ALU.R", "kein Zielport"),
    ("main: x -> R0", "unbekanntes Symbol"),
    ("main: nop\nmain: nop", "doppelt"),
    (".func f inline\n call f\n.endfunc\nmain: call f", "selbst"),
    (".func f inline\n ret\n.endfunc\nmain: f -> R0", "inline"),
    (".func main inline\n halt\n.endfunc", "inline"),
    (".func f fast\n.endfunc\nmain: halt", "Schlüsselwort"),
    ("OUT: halt", "reserviert"),
    ("main: #70000 -> R0", "16 Bit"),
    ("main: #64 -> IMMH", "IMMH"),
])
def test_errors(src, msg):
    with pytest.raises(AsmError, match=msg):
        assemble(src)


def test_case_insensitive_ports_and_alias():
    assert words("main: r0 -> alu.add") == words("main: R0 -> ALU.ADD")
    assert words(".alias x, R3\nmain: x -> OUT") == words("main: R3 -> OUT")


def test_data_section():
    res = assemble('.data\nv: .word 1, -1, v\ns: .asciz "Hi"\n.text\nmain: s -> R0')
    assert res.data == [1, 0xFFFF, 0, ord("H"), ord("i"), 0]
    assert res.text == [isa.encode_i(0, 3)]


@pytest.mark.parametrize("name", ["counter", "double", "hello", "echo", "sum"])
def test_ir_roundtrip(name):
    """IR -> Text -> IR ergibt denselben Maschinencode (Schnittstelle zum Compiler)."""
    src = (EXAMPLES / f"{name}.s").read_text()
    again = format_program(parse(src))
    assert assemble(again).text == assemble(src).text
