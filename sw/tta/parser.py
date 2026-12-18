"""Parser: Assembler-Text -> Move-IR (siehe docs/assembler.md)."""
from __future__ import annotations

import re

from . import isa
from .ir import (AsmError, BinOp, Call, Const, Directive, Func, FUNC_KEYWORDS, Here, Label,
                 Loc, Move, Num, Port, Program, Sym, UnOp)

_TOKEN = re.compile(r"""
    (?P<ws>\s+)
  | (?P<comment>;.*)
  | (?P<string>"(?:\\.|[^"\\])*")
  | (?P<char>'(?:\\.|[^'\\])')
  | (?P<number>0[xX][0-9a-fA-F_]+|0[bB][01_]+|[0-9][0-9_]*)
  | (?P<directive>\.[A-Za-z_]\w*)
  | (?P<name>[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)
  | (?P<op>->|<<|>>|[-+*/%&|^~()#$?:,])
""", re.VERBOSE)

_ESC = {"n": "\n", "r": "\r", "t": "\t", "0": "\0", "\\": "\\", "'": "'", '"': '"'}

PSEUDOS = {"nop", "halt", "ret", "call"}
_RESERVED = {n.upper() for n in isa.PORT_NAMES} | {p.upper() for p in PSEUDOS} | {"LO", "HI"}


def _unescape(body: str, loc: Loc) -> str:
    out, i = [], 0
    while i < len(body):
        c = body[i]
        if c == "\\":
            i += 1
            if i >= len(body) or body[i] not in _ESC:
                raise AsmError(f"unbekannte Escape-Sequenz in {body!r}", loc)
            out.append(_ESC[body[i]])
        else:
            out.append(c)
        i += 1
    return "".join(out)


class _Tokens:
    def __init__(self, line: str, loc: Loc):
        self.loc = loc
        self.toks: list[tuple[str, str]] = []
        pos = 0
        while pos < len(line):
            m = _TOKEN.match(line, pos)
            if not m:
                raise AsmError(f"unerwartetes Zeichen {line[pos]!r}", loc)
            kind = m.lastgroup
            pos = m.end()
            if kind == "comment":
                break
            if kind != "ws":
                self.toks.append((kind, m.group()))
        self.i = 0

    def peek(self, k: int = 0):
        j = self.i + k
        return self.toks[j] if j < len(self.toks) else (None, None)

    def next(self):
        t = self.peek()
        self.i += 1
        return t

    def at_end(self) -> bool:
        return self.i >= len(self.toks)

    def accept(self, value: str) -> bool:
        if self.peek()[1] == value:
            self.i += 1
            return True
        return False

    def expect(self, value: str):
        if not self.accept(value):
            raise AsmError(f"'{value}' erwartet, gefunden {self.peek()[1]!r}", self.loc)

    def expect_end(self):
        if not self.at_end():
            raise AsmError(f"unerwartet: {self.peek()[1]!r}", self.loc)

    # --- Ausdrücke ---------------------------------------------------
    _LEVELS = [["|"], ["^"], ["&"], ["<<", ">>"], ["+", "-"], ["*", "/", "%"]]

    def expr(self, level: int = 0):
        if level == len(self._LEVELS):
            return self.unary()
        left = self.expr(level + 1)
        while self.peek()[0] == "op" and self.peek()[1] in self._LEVELS[level]:
            op = self.next()[1]
            left = BinOp(op, left, self.expr(level + 1))
        return left

    def unary(self):
        if self.peek() in (("op", "-"), ("op", "~")):
            op = self.next()[1]
            arg = self.unary()
            if op == "-" and isinstance(arg, Num):
                return Num(-arg.value)
            return UnOp(op, arg)
        return self.atom()

    def atom(self):
        kind, val = self.next()
        if kind == "number":
            v = val.replace("_", "").lower()
            return Num(int(v, 16) if v.startswith("0x") else int(v, 2) if v.startswith("0b") else int(v))
        if kind == "char":
            return Num(ord(_unescape(val[1:-1], self.loc)))
        if kind == "op" and val == "$":
            return Here()
        if kind == "op" and val == "(":
            e = self.expr()
            self.expect(")")
            return e
        if kind == "name":
            if val.lower() in ("lo", "hi") and self.peek()[1] == "(":
                self.next()
                e = self.expr()
                self.expect(")")
                return Call(val.lower(), e)
            if "." in val or val.upper() in _RESERVED:
                raise AsmError(f"'{val}' ist ein Portname und kein Wert", self.loc)
            return Sym(val)
        raise AsmError(f"Ausdruck erwartet, gefunden {val!r}", self.loc)


class Parser:
    def __init__(self):
        self.aliases: dict[str, str] = {}  # NAME -> kanonischer Portname

    def resolve_port(self, name: str) -> str | None:
        if name in self.aliases:
            return self.aliases[name]
        up = name.upper()
        return up if up in isa.PORT_NAMES else None

    def parse(self, text: str, filename: str = "<input>") -> Program:
        prog = Program()
        func: Func | None = None
        for lineno, line in enumerate(text.splitlines(), 1):
            loc = Loc(filename, lineno, line.rstrip())
            toks = _Tokens(line, loc)
            target = func.body if func else prog.items
            # Marken
            while toks.peek()[0] == "name" and toks.peek(1) == ("op", ":"):
                name = toks.next()[1]
                toks.next()
                self._check_label(name, loc)
                target.append(Label(name, loc))
            if toks.at_end():
                continue
            kind, val = toks.peek()
            if kind == "directive":
                d = val.lower()
                if d == ".func":
                    if func:
                        raise AsmError(".func innerhalb von .func", loc)
                    toks.next()
                    k, name = toks.next()
                    if k != "name":
                        raise AsmError("Funktionsname erwartet", loc)
                    self._check_label(name, loc)
                    kws = set()
                    while not toks.at_end():
                        k, kw = toks.next()
                        if k != "name" or kw.lower() not in FUNC_KEYWORDS:
                            raise AsmError(f"unbekanntes Schlüsselwort {kw!r} "
                                           f"(erlaubt: {', '.join(sorted(FUNC_KEYWORDS))})", loc)
                        kws.add(kw.lower())
                    func = Func(name, frozenset(kws), [], loc)
                    prog.items.append(func)
                    continue
                if d == ".endfunc":
                    if not func:
                        raise AsmError(".endfunc ohne .func", loc)
                    toks.next()
                    toks.expect_end()
                    func = None
                    continue
                item = self._directive(toks, loc, in_func=func is not None)
            else:
                item = self._statement(toks, loc)
            if item is not None:
                target.append(item)
        if func:
            raise AsmError(f".endfunc für '{func.name}' fehlt", func.loc)
        return prog

    def _check_label(self, name: str, loc: Loc):
        if "." in name or name.upper() in _RESERVED or name in self.aliases:
            raise AsmError(f"'{name}' ist reserviert und kann keine Marke sein", loc)

    def _directive(self, toks: _Tokens, loc: Loc, in_func: bool):
        d = toks.next()[1].lower()[1:]
        if d in ("text", "data"):
            if in_func:
                raise AsmError(f".{d} ist in einer Funktion nicht erlaubt", loc)
            toks.expect_end()
            return Directive(d, (), loc)
        if d == "org":
            e = toks.expr()
            toks.expect_end()
            return Directive("org", (e,), loc)
        if d == "equ":
            k, name = toks.next()
            if k != "name":
                raise AsmError(".equ erwartet einen Namen", loc)
            self._check_label(name, loc)
            toks.expect(",")
            e = toks.expr()
            toks.expect_end()
            return Directive("equ", (name, e), loc)
        if d == "alias":
            k, name = toks.next()
            if k != "name":
                raise AsmError(".alias erwartet einen Namen", loc)
            self._check_label(name, loc)
            toks.expect(",")
            k, port = toks.next()
            real = self.resolve_port(port) if k == "name" else None
            if real is None:
                raise AsmError(f"'{port}' ist kein Port", loc)
            toks.expect_end()
            self.aliases[name] = real
            return None
        if d == "word":
            args = [toks.expr()]
            while toks.accept(","):
                args.append(toks.expr())
            toks.expect_end()
            return Directive("word", tuple(args), loc)
        if d == "space":
            e = toks.expr()
            toks.expect_end()
            return Directive("space", (e,), loc)
        if d in ("ascii", "asciz"):
            k, s = toks.next()
            if k != "string":
                raise AsmError(f".{d} erwartet einen String", loc)
            toks.expect_end()
            return Directive(d, (_unescape(s[1:-1], loc),), loc)
        raise AsmError(f"unbekannte Direktive .{d}", loc)

    def _statement(self, toks: _Tokens, loc: Loc) -> Move:
        guard = None
        if toks.peek() == ("op", "?"):
            toks.next()
            k, v = toks.next()
            if v not in ("0", "1"):
                raise AsmError("Guard muss ?0 oder ?1 sein", loc)
            guard = int(v)
        kind, val = toks.peek()
        word = val.lower() if kind == "name" else None
        # Pseudo-Befehle
        if word in PSEUDOS and toks.peek(1)[1] != "->":
            toks.next()
            if word == "ret":
                toks.expect_end()
                return Move(Port("PC.RA"), "PC.JMP", guard, loc)
            if guard is not None:
                raise AsmError(f"'{word}' kann keinen Guard haben (i-Move)" if word != "nop"
                               else "'nop' mit Guard ergibt keinen Sinn", loc)
            if word == "nop":
                toks.expect_end()
                return Move(Port("R0"), "R0", None, loc)
            if word == "halt":
                toks.expect_end()
                return Move(Const(Num(0)), "PC.JR", None, loc)
            k, name = toks.next()  # call
            if k != "name":
                raise AsmError("call erwartet einen Funktionsnamen", loc)
            toks.expect_end()
            return Move(Const(Sym(name)), "PC.CALL", None, loc)
        # Quelle
        if toks.accept("#"):
            src = Const(toks.expr())
        else:
            k, v = toks.next()
            if k != "name":
                raise AsmError(f"Quelle erwartet, gefunden {v!r}", loc)
            port = self.resolve_port(v)
            if port is not None:
                if port not in isa.SRC_PORTS:
                    raise AsmError(f"{port} ist kein Quellport", loc)
                src = Port(port)
            else:
                src = Const(Sym(v))
        toks.expect("->")
        k, v = toks.next()
        port = self.resolve_port(v) if k == "name" else None
        if port is None:
            raise AsmError(f"Zielport erwartet, gefunden {v!r}", loc)
        if port not in isa.DST_PORTS:
            raise AsmError(f"{port} ist kein Zielport", loc)
        toks.expect_end()
        if guard is not None and isinstance(src, Const):
            raise AsmError("Guard geht nur bei r-Moves; das i-Format hat kein Guard-Feld", loc)
        return Move(src, port, guard, loc)


def parse(text: str, filename: str = "<input>") -> Program:
    return Parser().parse(text, filename)
