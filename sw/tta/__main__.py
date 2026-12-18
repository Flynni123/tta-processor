"""Kommandozeile: python -m tta {asm,run,ir} ...

  python -m tta asm  prog.s [-o build/prog]       .hex .bin .lst (.dhex) schreiben
  python -m tta run  prog.s|prog.hex [Optionen]    im Emulator ausführen
  python -m tta ir   prog.s                        Move-IR wieder als Text ausgeben
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .assembler import assemble_file
from .emulator import TTA
from .ir import AsmError, format_program
from .parser import parse


def _read_hex(path: Path) -> list[int]:
    return [int(t, 16) for t in path.read_text().split() if not t.startswith(("//", "@"))]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m tta", description="TTA-Assembler und Emulator")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("asm", help="assemblieren")
    a.add_argument("source")
    a.add_argument("-o", "--output", help="Basisname der Ausgabe (Standard: neben der Quelle)")

    r = sub.add_parser("run", help="im Emulator ausführen")
    r.add_argument("program", help=".s (wird assembliert) oder .hex")
    r.add_argument("--data", help=".dhex mit Initialwerten des Datenspeichers")
    r.add_argument("--max-cycles", type=int, default=1_000_000)
    r.add_argument("--trace", action="store_true", help="jeden Move ausgeben")
    r.add_argument("--in", dest="in_pins", type=lambda s: int(s, 0), default=0, help="Wert der IN-Pins")
    r.add_argument("--rx", default="", help="Text, der über UART RX ankommt (Escapes wie \\n erlaubt)")
    r.add_argument("--no-uart-timing", action="store_true", help="UART-TX ist nie beschäftigt")
    r.add_argument("--mem", action="append", default=[], metavar="A:B",
                   help="Datenspeicher von A bis B (exklusiv) ausgeben")

    i = sub.add_parser("ir", help="Move-IR als Text ausgeben")
    i.add_argument("source")

    args = ap.parse_args(argv)
    try:
        if args.cmd == "asm":
            res = assemble_file(args.source)
            base = Path(args.output) if args.output else Path(args.source).with_suffix("")
            for p in res.write(base):
                print(p)
            print(f"{len(res.text)} Befehlsworte, {len(res.data)} Datenworte")
            return 0
        if args.cmd == "ir":
            src = Path(args.source)
            sys.stdout.write(format_program(parse(src.read_text(), str(src))))
            return 0
        # run
        path = Path(args.program)
        if path.suffix == ".hex":
            prog = _read_hex(path)
            data = _read_hex(Path(args.data)) if args.data else []
        else:
            res = assemble_file(path)
            prog, data = res.text, res.data
        cpu = TTA(prog, data, in_pins=args.in_pins, uart_timing=not args.no_uart_timing)
        cpu.on_tx = lambda b: (sys.stdout.write(chr(b)), sys.stdout.flush())
        if args.trace:
            cpu.trace = lambda line: print(line, file=sys.stderr)
        if args.rx:
            cpu.uart_send(args.rx.encode().decode("unicode_escape"))
        cpu.run(args.max_cycles)
        if cpu.tx_text and not cpu.tx_text.endswith("\n"):
            print()
        sys.stdout.flush()
        print("--", file=sys.stderr)
        print(cpu.state(), file=sys.stderr)
        outs = cpu.out_values
        if outs:
            shown = ", ".join(str(v) for v in outs[:40]) + (" ..." if len(outs) > 40 else "")
            print(f"OUT-Verlauf ({len(outs)}): {shown}", file=sys.stderr)
        for e in cpu.events:
            if e.kind == "warn":
                print(f"Warnung (Takt {e.cycle}): {e.value}", file=sys.stderr)
        for spec in args.mem:
            lo, hi = (int(x, 0) for x in spec.split(":"))
            for base in range(lo, hi, 8):
                row = " ".join(f"{cpu.mem[k]:04x}" for k in range(base, min(base + 8, hi)))
                print(f"MEM[{base:04x}]  {row}", file=sys.stderr)
        if not cpu.halted:
            print(f"kein halt nach {args.max_cycles} Takten", file=sys.stderr)
            return 2
        return 0
    except AsmError as e:
        print(f"Fehler: {e}", file=sys.stderr)
        if e.loc and e.loc.text:
            print(f"    {e.loc.text.strip()}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
