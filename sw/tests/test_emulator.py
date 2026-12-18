from pathlib import Path

from tta.assembler import assemble
from tta.emulator import TTA, load_image

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def build(src):
    """Assembliert, schreibt die Ausgabedateien und lädt sie wieder, wie `python -m tta run`."""
    import tempfile
    d = Path(tempfile.mkdtemp(prefix="tta-"))
    assemble(src).write(d / "prog")
    return load_image(d / "prog.hex")


def run(src, **kw):
    prog, data = build(src)
    cpu = TTA(prog, data, **kw)
    cpu.run(200_000)
    return cpu


def run_example(name, **kw):
    return run((EXAMPLES / f"{name}.s").read_text(), **kw)


def test_counter_counts_0_to_9_and_repeats():
    cpu = TTA(*build((EXAMPLES / "counter.s").read_text()))
    cpu.run(200)
    assert not cpu.halted
    assert cpu.out_values[:20] == list(range(10)) * 2


def test_double():
    cpu = run_example("double")
    assert cpu.halted
    assert cpu.regs[1] == 0x2468 and cpu.regs[0] == 10 and cpu.out_values == [10]


def test_hello_uart():
    cpu = run_example("hello")
    assert cpu.halted and cpu.tx_text == "Hallo, TTA!\n"
    assert not [e for e in cpu.events if e.kind == "warn"]


def test_echo():
    cpu = TTA(*build((EXAMPLES / "echo.s").read_text()))
    cpu.uart_send("hi.")
    cpu.run(100_000)
    assert cpu.halted and cpu.tx_text == "hi."


def test_sum_and_guard():
    cpu = run_example("sum")
    assert cpu.regs[2] == 31 and cpu.mem[8] == 31 and cpu.out_values == [31]


def test_alu_and_compare():
    cpu = run("""main:
        #-3 -> ALU.A
        #2 -> CMP.LT
        FLAG -> R0          ; -3 < 2 vorzeichenbehaftet
        #2 -> CMP.LTU
        FLAG -> R1          ; 0xFFFD < 2 vorzeichenlos: nein
        #0x8001 -> ALU.A
        #1 -> ALU.SHR
        ALU.R -> R2
        #17 -> ALU.SHL      ; nur untere 4 Bit: Shift um 1
        ALU.R -> R3
        #1 -> ALU.SUB
        ALU.R -> R4
        halt""")
    assert cpu.regs[:5] == [1, 0, 0x4000, 0x0002, 0x8000]


def test_immh_cancelled_by_r_move():
    cpu = run("main: #1 -> IMMH\n nop\n #5 -> R0\n halt")
    assert cpu.regs[0] == 5


def test_call_and_ret():
    cpu = run(".func f\n #7 -> R0\n ret\n.endfunc\nmain: call f\n R0 -> OUT\n halt")
    assert cpu.out_values == [7]


def test_uart_rx_overflow():
    prog, _ = build("main: #0 -> UART.DIV\nwait: #-1 -> ALU.A\n #0 -> ALU.ADD\n"
                   " UART.OF -> ALU.A\n #0 -> CMP.EQ\n wait -> PC.JT\n UART.RX -> R0\n halt")
    cpu = TTA(prog)
    cpu.uart_send(bytes(range(1, 11)))
    cpu.run(10_000)
    assert cpu.halted and cpu.regs[0] == 1
    assert len(cpu.rx_queue) == 7


def test_in_pins():
    cpu = run("main: IN -> R0\n halt", in_pins=0xFF)
    assert cpu.regs[0] == 0x7F


def test_bin_and_hex_images_are_identical(tmp_path):
    res = assemble((EXAMPLES / "hello.s").read_text())
    res.write(tmp_path / "hello")
    hex_prog, data = load_image(tmp_path / "hello.hex")
    bin_prog, _ = load_image(tmp_path / "hello.bin")
    assert hex_prog == bin_prog == res.text and data == res.data
