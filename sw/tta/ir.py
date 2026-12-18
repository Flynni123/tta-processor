"""Move-IR: die gemeinsame Zwischendarstellung von Parser, Backend und (später) Compiler.

Ein Programm ist eine Liste von Items (Move, Label, Directive, Func). Ausdrücke
bleiben symbolisch, bis das Backend das Layout kennt.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Callable, Union


class AsmError(Exception):
    def __init__(self, msg: str, loc: "Loc | None" = None):
        self.loc = loc
        super().__init__(f"{loc}: {msg}" if loc else msg)


@dataclass(frozen=True)
class Loc:
    file: str = "<ir>"
    line: int = 0
    text: str = ""

    def __str__(self) -> str:
        return f"{self.file}:{self.line}"


# --- Ausdrücke -----------------------------------------------------------

@dataclass(frozen=True)
class Num:
    value: int


@dataclass(frozen=True)
class Sym:
    name: str


@dataclass(frozen=True)
class Here:
    """`$`: Adresse der aktuellen Zeile."""


@dataclass(frozen=True)
class UnOp:
    op: str  # "-" oder "~"
    arg: "Expr"


@dataclass(frozen=True)
class BinOp:
    op: str
    left: "Expr"
    right: "Expr"


@dataclass(frozen=True)
class Call:
    func: str  # "lo" oder "hi"
    arg: "Expr"


Expr = Union[Num, Sym, Here, UnOp, BinOp, Call]


def map_syms(e: Expr, fn: Callable[[str], str]) -> Expr:
    """Benennt alle Symbole in einem Ausdruck um."""
    if isinstance(e, Sym):
        return Sym(fn(e.name))
    if isinstance(e, UnOp):
        return UnOp(e.op, map_syms(e.arg, fn))
    if isinstance(e, BinOp):
        return BinOp(e.op, map_syms(e.left, fn), map_syms(e.right, fn))
    if isinstance(e, Call):
        return Call(e.func, map_syms(e.arg, fn))
    return e


def syms_of(e: Expr) -> set[str]:
    if isinstance(e, Sym):
        return {e.name}
    if isinstance(e, UnOp):
        return syms_of(e.arg)
    if isinstance(e, BinOp):
        return syms_of(e.left) | syms_of(e.right)
    if isinstance(e, Call):
        return syms_of(e.arg)
    return set()


# --- Operanden und Items -------------------------------------------------

@dataclass(frozen=True)
class Port:
    name: str  # kanonischer Name aus isa.py, z. B. "ALU.ADD"


@dataclass(frozen=True)
class Const:
    expr: Expr


@dataclass
class Move:
    src: Union[Port, Const]
    dst: str
    guard: int | None = None  # None, 0 oder 1
    loc: Loc = field(default_factory=Loc)
    note: str = ""  # z. B. "inline double" für das Listing

    @property
    def is_ret(self) -> bool:
        return isinstance(self.src, Port) and self.src.name == "PC.RA" and self.dst == "PC.JMP"


@dataclass
class Label:
    name: str
    loc: Loc = field(default_factory=Loc)


@dataclass
class Directive:
    name: str  # text, data, org, equ, word, space, ascii, asciz
    args: tuple = ()
    loc: Loc = field(default_factory=Loc)


@dataclass
class Func:
    name: str
    keywords: frozenset[str] = frozenset()
    body: list = field(default_factory=list)
    loc: Loc = field(default_factory=Loc)


Item = Union[Move, Label, Directive, Func]

FUNC_KEYWORDS = {"inline", "keep"}


@dataclass
class Program:
    items: list = field(default_factory=list)


# --- IR -> Text ----------------------------------------------------------

_PREC = {"|": 1, "^": 2, "&": 3, "<<": 4, ">>": 4, "+": 5, "-": 5, "*": 6, "/": 6, "%": 6}


def format_expr(e: Expr, prec: int = 0) -> str:
    if isinstance(e, Num):
        return str(e.value) if -512 <= e.value <= 1023 else hex(e.value) if e.value >= 0 else str(e.value)
    if isinstance(e, Sym):
        return e.name
    if isinstance(e, Here):
        return "$"
    if isinstance(e, UnOp):
        return f"{e.op}{format_expr(e.arg, 7)}"
    if isinstance(e, Call):
        return f"{e.func}({format_expr(e.arg)})"
    p = _PREC[e.op]
    s = f"{format_expr(e.left, p)} {e.op} {format_expr(e.right, p + 1)}"
    return f"({s})" if p < prec else s


def format_item(it: Item, indent: str = "        ") -> str:
    if isinstance(it, Label):
        return f"{it.name}:"
    if isinstance(it, Move):
        if it.is_ret:
            return f"{indent}{'' if it.guard is None else f'?{it.guard} '}ret"
        g = "" if it.guard is None else f"?{it.guard} "
        src = it.src.name if isinstance(it.src, Port) else "#" + format_expr(it.src.expr)
        return f"{indent}{g}{src} -> {it.dst}"
    if isinstance(it, Directive):
        if it.name in ("text", "data"):
            return f"{indent}.{it.name}"
        if it.name == "equ":
            return f"{indent}.equ {it.args[0]}, {format_expr(it.args[1])}"
        if it.name in ("ascii", "asciz"):
            return f"{indent}.{it.name} {_quote(it.args[0])}"
        return f"{indent}.{it.name} " + ", ".join(format_expr(a) for a in it.args)
    if isinstance(it, Func):
        kws = "".join(f" {k}" for k in sorted(it.keywords))
        lines = [f".func {it.name}{kws}"] + [format_item(b, indent) for b in it.body] + [".endfunc"]
        return "\n".join(lines)
    raise TypeError(it)


def format_program(prog: Program) -> str:
    return "\n".join(format_item(it) for it in prog.items) + "\n"


def _quote(s: str) -> str:
    out = s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    out = out.replace("\r", "\\r").replace("\t", "\\t").replace("\0", "\\0")
    return f'"{out}"'


__all__ = [n for n in dir() if not n.startswith("_")] + ["replace"]
