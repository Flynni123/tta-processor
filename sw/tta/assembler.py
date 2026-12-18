"""Assembler-Backend: Move-IR -> Maschinencode.

Schritte: Funktionen auflösen (lokale Marken, inline, unbenutzte entfernen),
Startsprung zu `main`, Layout mit Relaxation, Kodierung, Ausgabedateien.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import isa
from .ir import (AsmError, BinOp, Call, Const, Directive, Func, Here, Label, Loc, Move, Num,
                 Port, Program, Sym, UnOp, map_syms, syms_of)
from .parser import parse


@dataclass
class Result:
    text: list[int]                      # Programmworte ab Adresse 0
    data: list[int]                      # Initialwerte des Datenspeichers ab Adresse 0
    symbols: dict[str, tuple[str, int]]  # Name -> (Abschnitt, Adresse/Wert)
    listing: list[str] = field(default_factory=list)

    def hex(self, words: list[int] | None = None) -> str:
        return "".join(f"{w:04x}\n" for w in (self.text if words is None else words))

    def bin(self) -> bytes:
        return b"".join(w.to_bytes(2, "big") for w in self.text)

    def write(self, base: str | Path) -> list[Path]:
        base = Path(base)
        base.parent.mkdir(parents=True, exist_ok=True)
        out = [base.with_suffix(".hex"), base.with_suffix(".bin"), base.with_suffix(".lst")]
        out[0].write_text(self.hex())
        out[1].write_bytes(self.bin())
        out[2].write_text("\n".join(self.listing) + "\n")
        if self.data:
            p = base.with_suffix(".dhex")
            p.write_text(self.hex(self.data))
            out.append(p)
        return out


# --- Schritt 1: Funktionen auflösen ----------------------------------------

class _Flattener:
    def __init__(self, prog: Program):
        self.funcs: dict[str, Func] = {}
        for it in prog.items:
            if isinstance(it, Func):
                if it.name in self.funcs:
                    raise AsmError(f"Funktion '{it.name}' doppelt definiert", it.loc)
                self.funcs[it.name] = it
        self.inline = {n for n, f in self.funcs.items() if "inline" in f.keywords}
        self.counter: dict[str, int] = {}
        if "main" in self.inline:
            raise AsmError("main darf nicht inline sein", self.funcs["main"].loc)

    @staticmethod
    def _locals(body: list) -> set[str]:
        return {it.name for it in body if isinstance(it, Label)}

    def _check_inline_refs(self, e, loc: Loc):
        bad = syms_of(e) & self.inline
        if bad:
            raise AsmError(f"Adresse der inline-Funktion '{sorted(bad)[0]}' kann man nicht nehmen", loc)

    def expand(self, body: list, rename, stack: tuple[str, ...]) -> list:
        """Benennt Symbole um und setzt inline-Funktionen ein."""
        out = []
        for it in body:
            if isinstance(it, Label):
                out.append(Label(rename(it.name), it.loc))
            elif isinstance(it, Directive):
                args = tuple(map_syms(a, rename) if not isinstance(a, str) else a for a in it.args)
                for a in args:
                    if not isinstance(a, str):
                        self._check_inline_refs(a, it.loc)
                out.append(Directive(it.name, args, it.loc))
            elif isinstance(it, Move):
                if (it.dst == "PC.CALL" and isinstance(it.src, Const) and isinstance(it.src.expr, Sym)
                        and rename(it.src.expr.name) in self.inline):
                    out.extend(self.inline_copy(rename(it.src.expr.name), stack, it.loc))
                    continue
                src = it.src
                if isinstance(src, Const):
                    src = Const(map_syms(src.expr, rename))
                    self._check_inline_refs(src.expr, it.loc)
                out.append(Move(src, it.dst, it.guard, it.loc, it.note))
            else:
                raise AsmError("Funktion in Funktion", it.loc)
        return out

    def inline_copy(self, name: str, stack: tuple[str, ...], loc: Loc) -> list:
        if name in stack:
            raise AsmError(f"inline-Funktion '{name}' ruft sich selbst auf ({' -> '.join(stack + (name,))})", loc)
        f = self.funcs[name]
        k = self.counter.get(name, 0)
        self.counter[name] = k + 1
        prefix = f"{name}#{k}"
        local = self._locals(f.body)
        rename = lambda n: f"{prefix}::{n}" if n in local else n  # noqa: E731
        end = f"{prefix}::__end"
        body = list(f.body)
        # ret am Ende fällt weg (nur wenn danach keine Marke mehr kommt)
        if body and isinstance(body[-1], Move) and body[-1].is_ret and body[-1].guard is None:
            body = body[:-1]
        conv = []
        for it in body:
            if isinstance(it, Move) and it.is_ret:
                port = {None: "PC.JR", 1: "PC.JT", 0: "PC.JF"}[it.guard]
                conv.append(Move(Const(Sym(end)), port, None, it.loc))
            else:
                conv.append(it)
        out = self.expand(conv, rename, stack + (name,))
        out.append(Label(end, loc))
        for it in out:
            if isinstance(it, Move) and not it.note:
                it.note = f"inline {name}"
        return out

    def run(self, prog: Program) -> tuple[list, list, set[str]]:
        """Liefert (Text-Items, Data-Items, entfernte Funktionen)."""
        ident = lambda n: n  # noqa: E731
        bodies: dict[str, list] = {}
        for name, f in self.funcs.items():
            if name in self.inline:
                continue
            local = self._locals(f.body)
            rename = (lambda loc_, fn: (lambda n: f"{fn}::{n}" if n in loc_ else n))(local, name)
            body = [Label(name, f.loc)] + self.expand(f.body, rename, (name,))
            bodies[name] = body

        text, data, section = [], [], "text"
        order: list = []  # Text-Stream mit Platzhaltern ("func", name)
        for it in prog.items:
            if isinstance(it, Func):
                if it.name not in self.inline:
                    order.append(("func", it.name))
                continue
            if isinstance(it, Directive) and it.name in ("text", "data"):
                section = it.name
                continue
            if section == "data":
                if isinstance(it, Move):
                    raise AsmError("Moves gehören in .text", it.loc)
                data.extend(self.expand([it], ident, ()))
            else:
                order.extend(self.expand([it], ident, ()))

        # Erreichbarkeit: Wurzeln sind Code außerhalb von Funktionen, main, keep, Daten
        def refs(items):
            s = set()
            for it in items:
                if isinstance(it, Move) and isinstance(it.src, Const):
                    s |= syms_of(it.src.expr)
                elif isinstance(it, Directive):
                    for a in it.args:
                        if not isinstance(a, str):
                            s |= syms_of(a)
            return s
        top = [x for x in order if not isinstance(x, tuple)]
        live = {n for n, f in self.funcs.items() if n in bodies and ("keep" in f.keywords or n == "main")}
        roots = refs(top) | refs(data)
        live |= roots & set(bodies)
        work = list(live)
        while work:
            n = work.pop()
            for r in refs(bodies[n]) & set(bodies):
                if r not in live:
                    live.add(r)
                    work.append(r)
        for x in order:
            if isinstance(x, tuple):
                if x[1] in live:
                    text.extend(bodies[x[1]])
            else:
                text.append(x)
        removed = set(bodies) - live
        return text, data, removed


def _div(a: int, b: int) -> int:
    q = abs(a) // abs(b)  # rundet wie C gegen 0
    return q if (a < 0) == (b < 0) else -q


_OPS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b,
        "/": _div, "%": lambda a, b: a - b * _div(a, b),
        "&": lambda a, b: a & b, "|": lambda a, b: a | b, "^": lambda a, b: a ^ b,
        "<<": lambda a, b: a << b, ">>": lambda a, b: a >> b}


# --- Schritt 2: Layout, Relaxation, Kodierung ------------------------------

class _Layout:
    def __init__(self, text: list, data: list):
        self.text = text
        self.data = data
        self.equs: dict[str, tuple] = {}
        self.labels: dict[str, tuple[str, int]] = {}
        self.size = {id(it): 1 for it in text if isinstance(it, Move)}

    def collect(self):
        """Adressen aller Marken bei aktuellen Befehlslängen."""
        self.labels = {}
        self.equs = {}
        for section, items in (("text", self.text), ("data", self.data)):
            addr = 0
            for it in items:
                if isinstance(it, Label):
                    if it.name in self.labels or it.name in self.equs:
                        raise AsmError(f"Marke '{it.name}' doppelt definiert", it.loc)
                    self.labels[it.name] = (section, addr)
                elif isinstance(it, Move):
                    addr += self.size[id(it)]
                elif isinstance(it, Directive):
                    if it.name == "equ":
                        if it.args[0] in self.equs:
                            raise AsmError(f"'{it.args[0]}' doppelt definiert", it.loc)
                        self.equs[it.args[0]] = (it.args[1], it.loc, addr)
                    else:
                        addr = self._advance(it, addr, section)
        for name in self.equs:
            if name in self.labels:
                raise AsmError(f"'{name}' doppelt definiert", self.equs[name][1])

    def _advance(self, it: Directive, addr: int, section: str) -> int:
        if it.name == "equ":
            return addr
        if it.name == "org":
            target = self.eval(it.args[0], addr, it.loc)
            if target < addr:
                raise AsmError(f".org {target:#x} liegt hinter der aktuellen Adresse {addr:#x}", it.loc)
            return target
        if it.name == "word":
            return addr + len(it.args)
        if it.name == "space":
            return addr + self.eval(it.args[0], addr, it.loc)
        if it.name == "ascii":
            return addr + len(it.args[0])
        if it.name == "asciz":
            return addr + len(it.args[0]) + 1
        raise AsmError(f".{it.name} hier nicht erlaubt", it.loc)

    def eval(self, e, here: int, loc: Loc, _seen=()) -> int:
        if isinstance(e, Num):
            return e.value
        if isinstance(e, Here):
            return here
        if isinstance(e, Sym):
            if e.name in self.labels:
                return self.labels[e.name][1]
            if e.name in self.equs:
                if e.name in _seen:
                    raise AsmError(f".equ '{e.name}' hängt von sich selbst ab", loc)
                ex, eloc, eaddr = self.equs[e.name]  # `$` gilt am Ort der Definition
                return self.eval(ex, eaddr, eloc, _seen + (e.name,))
            shown = e.name.split("::")[-1]
            raise AsmError(f"unbekanntes Symbol '{shown}'", loc)
        if isinstance(e, UnOp):
            v = self.eval(e.arg, here, loc, _seen)
            return -v if e.op == "-" else ~v
        if isinstance(e, Call):
            v = self.eval(e.arg, here, loc, _seen) & 0xFFFF
            return v & 0x3FF if e.func == "lo" else (v >> 10) & 0x3F
        a = self.eval(e.left, here, loc, _seen)
        b = self.eval(e.right, here, loc, _seen)
        if e.op in ("/", "%") and b == 0:
            raise AsmError("Division durch 0", loc)
        if e.op in ("<<", ">>") and not 0 <= b < 64:
            raise AsmError(f"Shift um {b} Stellen", loc)
        return _OPS[e.op](a, b)

    def is_code_ref(self, e, _seen=()) -> bool:
        for s in syms_of(e):
            if s in self.labels and self.labels[s][0] == "text":
                return True
            if s in self.equs and s not in _seen and self.is_code_ref(self.equs[s][0], _seen + (s,)):
                return True
        return False

    def move_value(self, it: Move, addr: int, size: int) -> int:
        """Wert, den der (letzte) i-Move dieses Moves transportiert."""
        v = self.eval(it.src.expr, addr, it.loc)
        if it.dst in isa.REL_JUMP_PORTS and self.is_code_ref(it.src.expr):
            v -= addr + size - 1  # Offset zählt ab dem eigentlichen Sprungbefehl
        if not -0x8000 <= v <= 0xFFFF:
            raise AsmError(f"Wert {v} passt nicht in 16 Bit", it.loc)
        return v

    def iterate(self) -> bool:
        changed = False
        addr = 0
        prev_immh = False
        for it in self.text:
            if isinstance(it, Directive):
                addr = self._advance(it, addr, "text")
                prev_immh = False
                continue
            if not isinstance(it, Move):
                continue
            sz = self.size[id(it)]
            if isinstance(it.src, Const) and sz == 1 and not prev_immh and it.dst != "IMMH":
                v = self.move_value(it, addr, 1)
                if not isa.IMM_MIN <= v <= isa.IMM_MAX:
                    self.size[id(it)] = 2
                    changed = True
            prev_immh = it.dst == "IMMH" and isinstance(it.src, Const)
            addr += self.size[id(it)]
        return changed

    def encode(self) -> tuple[list[int], list[str]]:
        words: list[int] = []
        listing: list[str] = []
        prev_immh = False
        pending: list = []
        for it in self.text:
            addr = len(words)
            if isinstance(it, Label):
                if "#" not in it.name and "::__" not in it.name:
                    pending.append((it, f"{'':16}{it.name.split('::')[-1]}:"))
                continue
            for lab, line in pending:
                if not (isinstance(it, Move) and lab.loc == it.loc):
                    listing.append(line)
            pending = []
            if isinstance(it, Directive):
                new = self._advance(it, addr, "text")
                if it.name == "word":
                    words += [self.eval(a, addr, it.loc) & 0xFFFF for a in it.args]
                elif it.name in ("ascii", "asciz"):
                    words += [ord(c) & 0xFFFF for c in it.args[0]] + ([0] * (it.name == "asciz"))
                words += [0] * (new - len(words))
                listing.append(f"{addr:04x}  {'':10}{it.loc.text.strip()}")
                prev_immh = False
                continue
            sz = self.size[id(it)]
            if isinstance(it.src, Port):
                w = [isa.encode_r(isa.SRC_PORTS[it.src.name], isa.DST_PORTS[it.dst], it.guard)]
                prev_immh = False
            elif it.dst == "IMMH":
                v = self.eval(it.src.expr, addr, it.loc)
                if not 0 <= v <= 63:
                    raise AsmError(f"IMMH nimmt 0..63, nicht {v}", it.loc)
                w = [isa.encode_i(isa.DST_PORTS["IMMH"], v)]
                prev_immh = True
            else:
                v = self.move_value(it, addr, sz)
                if prev_immh:
                    if not -512 <= v <= 1023:
                        raise AsmError(f"nach IMMH sind 0..1023 erlaubt, nicht {v}", it.loc)
                    w = [isa.encode_i(isa.DST_PORTS[it.dst], v & 0x3FF)]
                elif sz == 1:
                    w = [isa.encode_i(isa.DST_PORTS[it.dst], v)]
                else:
                    v &= 0xFFFF
                    w = [isa.encode_i(isa.DST_PORTS["IMMH"], v >> 10),
                         isa.encode_i(isa.DST_PORTS[it.dst], v & 0x3FF)]
                prev_immh = False
            words += w
            src = it.loc.text.strip() or "(automatisch)"
            note = f"   ; {it.note}" if it.note else ""
            for i, word in enumerate(w):
                text = (src + note) if i == 0 else f"  (Teil 2, Wert {v:#06x})"
                listing.append(f"{addr + i:04x}  {word:04x}      {text}")
        return words, listing

    def encode_data(self) -> list[int]:
        out: list[int] = []
        for it in self.data:
            if not isinstance(it, Directive) or it.name == "equ":
                continue
            addr = len(out)
            new = self._advance(it, addr, "data")
            if it.name == "word":
                out += [self.eval(a, addr, it.loc) & 0xFFFF for a in it.args]
            elif it.name in ("ascii", "asciz"):
                out += [ord(c) & 0xFFFF for c in it.args[0]] + ([0] * (it.name == "asciz"))
            out += [0] * (new - len(out))
        return out


def assemble_program(prog: Program) -> Result:
    text, data, removed = _Flattener(prog).run(prog)

    def layout(items):
        lay = _Layout(items, data)
        lay.collect()
        for _ in range(1000):
            if not lay.iterate():
                break
            lay.collect()
        return lay

    lay = layout(text)
    if "main" not in lay.labels or lay.labels["main"][0] != "text":
        raise AsmError("Marke 'main' fehlt: jedes Programm braucht einen Einstieg 'main' in .text")
    if lay.labels["main"][1] != 0:
        start = Move(Const(Sym("main")), "PC.JR", None, Loc("<start>", 0, ""), "Startsprung zu main")
        lay = layout([start] + text)
    words, listing = lay.encode()
    if len(words) > 0x10000:
        raise AsmError("Programm größer als 64K Worte")
    datawords = lay.encode_data()
    symbols = {n: v for n, v in lay.labels.items() if "#" not in n and "::" not in n}
    for n in lay.equs:
        symbols[n] = ("equ", lay.eval(Sym(n), 0, None))
    sym_lines = [f"; {n:<20} {s:<5} {v:#06x}" for n, (s, v) in sorted(symbols.items(), key=lambda x: (x[1][0], x[1][1]))]
    if removed:
        sym_lines.append("; unbenutzt entfernt: " + ", ".join(sorted(removed)))
    listing = ["; Adr  Wort      Quelle"] + listing + [";", "; Symbole"] + sym_lines
    return Result(words, datawords, symbols, listing)


def assemble(text: str, filename: str = "<input>") -> Result:
    return assemble_program(parse(text, filename))


def assemble_file(path: str | Path) -> Result:
    path = Path(path)
    return assemble(path.read_text(), str(path))
