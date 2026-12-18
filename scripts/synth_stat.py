#!/usr/bin/env python3
"""Generische Yosys-Synthese des Kerns: Zellen und Flipflops je Einheit.

Ersetzt nicht den Tiny-Tapeout-Flow (GF180-Zellen, Platzierung), zeigt aber,
welche Einheit wie groß ist.   python3 scripts/synth_stat.py
"""
import re
import subprocess
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
FILES = " ".join(f"tta_{n}.v" for n in ("core", "regfile", "alu", "lsu", "io", "uart", "pc"))
script = (f"read_verilog -DSYNTHESIS {FILES}; synth -top tta_core; "
          "abc -g AND,NAND,OR,NOR,XOR,XNOR,MUX; opt_clean; stat")
out = subprocess.run(["yosys", "-p", script], cwd=SRC, capture_output=True, text=True, check=True).stdout
out = out[out.rindex("Printing statistics"):]
print(f"{'Einheit':14} {'Zellen':>7} {'FFs':>5}")
for blk in re.split(r"\n=== ", out)[1:]:
    name = "tta_regfile" if "regfile" in blk.split()[0] else blk.split()[0][:14]
    cells = re.search(r"(\d+)\s+cells", blk)
    ffs = sum(int(x) for x in re.findall(r"(\d+)\s+\$_S?DFF\w*", blk))
    print(f"{name:14} {cells.group(1) if cells else '?':>7} {ffs:>5}")
