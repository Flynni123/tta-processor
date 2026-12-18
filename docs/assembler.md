# TTA-Assembler: Grammatik (Entwurf v0.2)

Stand: 2026-12-18 (v0.2: `main`-Pflicht, Funktionen mit `inline`/`keep`). Grundlage ist der [ISA-Entwurf v0.1](https://claude.ai/artifact/Rh3ui9pjBhvgm9gsMGJWQU).

Eine Quellzeile beschreibt genau einen Move, also genau einen Takt. Die Schreibweise
übernimmt die Beispiele aus dem ISA-Entwurf unverändert: `Quelle -> Ziel`.

```asm
        .equ   LIMIT, 10

main:
start:  #0      -> R0
loop:   R0      -> OUT
        R0      -> ALU.A
        #1      -> ALU.ADD     ; ALU.R = R0 + 1
        ALU.R   -> R0
        R0      -> ALU.A
        #LIMIT  -> CMP.LT      ; FLAG = R0 < 10
        loop    -> PC.JT       ; Assembler rechnet #-6 aus
        start   -> PC.JR
```

## 1. Lexik

| Element        | Form                                                       | Beispiel                  |
| -------------- | ---------------------------------------------------------- | ------------------------- |
| Kommentar      | `;` bis Zeilenende                                         | `; Kommentar`             |
| Zahl           | dezimal, `0x` hex, `0b` binär, `_` als Trenner erlaubt     | `42`, `0x1F`, `0b1010_0001` |
| Zeichen        | `'c'`, Escapes `\n \r \t \0 \\ \'`                          | `'A'`, `'\n'`             |
| String         | `"..."`, gleiche Escapes (nur in `.ascii`/`.asciz`)        | `"Hallo\n"`               |
| Name           | `[A-Za-z_][A-Za-z0-9_]*`                                   | `loop`, `_tmp1`           |
| Portname       | Einheit `.` Port, oder Register `R0`–`R5`, `ZERO`, `FLAG`  | `ALU.ADD`, `R3`           |

- Portnamen, Pseudo-Befehle und Direktiven sind **nicht** case-sensitiv (`alu.add` = `ALU.ADD`).
- Marken und `.equ`-Namen **sind** case-sensitiv.
- Portnamen und Pseudo-Befehle sind reserviert und dürfen keine Marke sein.

## 2. Grammatik (EBNF)

```ebnf
program     = { line } ;
line        = { label } [ statement ] [ comment ] NEWLINE ;
label       = NAME ":" ;

statement   = move | pseudo | directive ;
move        = [ guard ] source "->" dest ;
guard       = "?1" | "?0" ;
source      = port_src | constant ;
constant    = "#" expr | NAME ;            (* bare Marke/.equ-Name = Kurzform von "#name" *)
dest        = port_dst ;

pseudo      = "nop" | "halt" | [ guard ] "ret" | "call" NAME ;

directive   = ".func" NAME { keyword } | ".endfunc"
            | ".text" | ".data"
            | ".org"   expr
            | ".equ"   NAME "," expr
            | ".alias" NAME "," port
            | ".word"  expr { "," expr }
            | ".space" expr
            | ".ascii" STRING | ".asciz" STRING ;

keyword     = "inline" | "keep" ;

expr        = or_e ;
or_e        = xor_e { "|" xor_e } ;
xor_e       = and_e { "^" and_e } ;
and_e       = shift_e { "&" shift_e } ;
shift_e     = add_e { ("<<" | ">>") add_e } ;
add_e       = mul_e { ("+" | "-") mul_e } ;
mul_e       = unary { ("*" | "/" | "%") unary } ;
unary       = [ "-" | "~" ] atom ;
atom        = NUMBER | CHAR | NAME | "$" | "(" expr ")" | func ;
func        = ("lo" | "hi") "(" expr ")" ;    (* lo = Bits 9..0, hi = Bits 15..10 *)
```

`$` ist die Adresse der aktuellen Zeile im aktuellen Abschnitt.

## 3. Moves

**r-Move:** `R0 -> ALU.A`. Quelle muss ein Quellport sein, Ziel ein Zielport. Ein Port in der
falschen Richtung (z. B. `ALU.A` als Quelle) ist ein Fehler.

**i-Move:** `#expr -> Ziel` oder kurz `name -> Ziel`. Passt der Wert in −512…511, wird es ein Befehl.
Sonst erzeugt der Assembler automatisch zwei: `#hi -> IMMH` und danach den i-Move mit den unteren 10 Bit.
Werte werden als 16 Bit genommen, `0xFFFF` und `-1` sind dasselbe.

```asm
        #0x1234 -> R1          ; wird zu: #0x04 -> IMMH / #0x234 -> R1
        #7      -> R1          ; ein Befehl
```

Wer das Präfix selbst schreiben will, kann es: `#0x04 -> IMMH` gefolgt von `#0x234 -> R1`.
Direkt nach einem `-> IMMH` nimmt der Assembler dann 0…1023 ohne Vorzeichenprüfung an.

**Guard:** `?1 R0 -> R1` (nur wenn FLAG = 1), `?0 …` (nur wenn FLAG = 0). Ein Guard geht nur bei
r-Moves; `?1 #5 -> R0` ist ein Fehler, weil das i-Format kein Guard-Feld hat.

## 4. Sprünge und Marken

Der Assembler kennt das Ziel jedes Sprungports und rechnet Marken passend um:

| Zielport                          | `marke -> …` bedeutet                         | `#zahl -> …` bedeutet |
| --------------------------------- | --------------------------------------------- | --------------------- |
| `PC.JMP`                          | absolute Adresse der Marke                    | absolute Adresse      |
| `PC.JR`, `PC.JT`, `PC.JF`, `PC.CALL` | Marke − Adresse dieses Sprungbefehls        | Offset unverändert    |

Regel: Enthält der Ausdruck eine Code-Marke, gilt er als Zieladresse und wird in einen Offset umgerechnet.
Ein reiner Zahlenwert ist der Offset selbst.

Liegt ein relatives Ziel weiter als ±512 Befehle weg, wird automatisch das IMMH-Präfix vorangestellt.
Der Offset zählt dann ab dem zweiten Befehl (dem eigentlichen Sprung). Der Assembler wiederholt das
Layout, bis sich keine Befehlslänge mehr ändert.

Eine Marke kann allein in einer Zeile stehen und gilt dann für die nächste Zeile mit Inhalt.

## 5. Pseudo-Befehle

Jeder Pseudo-Befehl ist genau ein Move, damit ein Programm und sein Listing 1:1 zusammenpassen.

| Pseudo | Wird zu            | Kodierung | Zweck                                         |
| ------ | ------------------ | --------- | --------------------------------------------- |
| `nop`  | `R0 -> R0`         | `0x0000`  | ein Takt ohne Wirkung (löscht IMMH-Präfix)    |
| `halt` | `#0 -> PC.JR`      | `0xE000`  | Endlosschleife auf sich selbst; der Emulator hält hier an |
| `ret`  | `PC.RA -> PC.JMP`  | `0x0317`  | Rückkehr aus Unterprogramm, Guard erlaubt (`?1 ret`) |
| `call f` | `f -> PC.CALL`   | –         | Unterprogramm aufrufen (bei `inline`: Rumpf einfügen) |

## 6. Programmstart und Funktionen

### Pflicht-Einstieg `main`

Jedes Programm braucht die Marke `main` im `.text`-Abschnitt, sonst bricht der Assembler mit
einem Fehler ab. Nach dem Reset beginnt die Hardware bei Adresse 0. Liegt `main` nicht dort,
setzt der Assembler an Adresse 0 automatisch einen Sprung `main -> PC.JR` (ein Befehl, bei
großer Entfernung zwei). Liegt `main` schon bei 0, entfällt der Sprung.

`main` kann eine einfache Marke sein (`main:`) oder eine Funktion (`.func main`). `main` darf
nicht `inline` sein.

### Funktionsblöcke

Eine Funktion ist ein Block zwischen `.func` und `.endfunc`. Hinter dem Namen stehen optional
Schlüsselwörter, die steuern, wie der Assembler die Funktion behandelt:

```asm
.func double inline
        R0      -> ALU.A
        R0      -> ALU.ADD
        ALU.R   -> R0
        ret
.endfunc

.func main
        #21     -> R0
        call double            ; Rumpf wird hier eingesetzt, kein Sprung
        R0      -> OUT
        halt
.endfunc
```

| Schlüsselwort | Wirkung |
| ------------- | ------- |
| *(keins)*     | normale Funktion: Aufruf über `PC.CALL`, Rückkehr über `ret` |
| `inline`      | jeder `call` wird durch eine Kopie des Rumpfs ersetzt; die Funktion selbst wird nicht abgelegt |
| `keep`        | Funktion wird abgelegt, auch wenn sie nie aufgerufen wird (sonst entfernt der Assembler unbenutzte Funktionen) |

Regeln:

- Marken innerhalb eines `.func`-Blocks sind lokal. `loop:` darf also in mehreren Funktionen
  vorkommen. Jede eingefügte Kopie einer `inline`-Funktion bekommt eigene Marken.
- Beim Einfügen fällt ein `ret` am Ende weg. Ein `ret` mitten im Rumpf wird zu einem Sprung ans
  Ende der Kopie, `?1 ret` zu `ende -> PC.JT` und `?0 ret` zu `ende -> PC.JF`.
- Eine `inline`-Funktion darf sich nicht selbst aufrufen, auch nicht über Umwege. Ihre Adresse
  kann man nicht nehmen (`double -> R0` ist dann ein Fehler).
- Code außerhalb von `.func`-Blöcken bleibt erlaubt und wird immer abgelegt, wie bisher.
- Weitere Schlüsselwörter lassen sich später ergänzen; unbekannte sind ein Fehler.

## 7. Abschnitte und Daten

Programm (Flash) und Daten (PSRAM) haben getrennte Adressräume, beide wortadressiert, 16 Bit pro Wort.

- `.text` (Standard am Dateianfang) sammelt Befehle ab Adresse 0.
- `.data` sammelt Datenworte ab Adresse 0 des Datenspeichers. Marken dort sind Datenadressen.
- `.org expr` setzt die Adresse im aktuellen Abschnitt (nur vorwärts).
- `.word 1, 2, label` legt Worte ab; `.space n` reserviert n Nullworte.
- `.ascii "Hi"` legt ein Zeichen pro Wort ab, `.asciz` hängt eine 0 an.
- `.equ N, expr` definiert eine Konstante; `.alias zaehler, R2` gibt einem Port einen zweiten Namen.

```asm
        .data
msg:    .asciz "Hallo\n"

        .text
        msg     -> R0          ; Datenadresse von msg
next:   R0      -> LSU.LD
        LSU.R   -> R1
        ...
```

## 8. Ausgabe

| Datei    | Inhalt                                                                 |
| -------- | ---------------------------------------------------------------------- |
| `.hex`   | ein Wort pro Zeile, 4 Hex-Ziffern, für `$readmemh` und Block-RAM       |
| `.bin`   | Programmworte big-endian, so wie das SPI-Flash sie liefert            |
| `.dhex`  | Initialwerte des Datenspeichers (nur wenn `.data` belegt ist)          |
| `.lst`   | Adresse, Kodierung und Quellzeile, Marken mit Adresse                  |

## 9. Move-IR für den späteren Compiler

Der Assembler arbeitet intern in drei Schritten. Der Compiler steigt später in Schritt 2 ein und muss
weder Offsets noch IMMH-Präfixe selbst berechnen:

1. **Parser:** Text → Liste von IR-Objekten.
2. **Move-IR:** `Move(guard, src, dst)`, `Label(name)`, `Directive(...)` und
   `Func(name, keywords, body)`. `src` ist ein `Port` oder ein
   `Const(expr)`; Ausdrücke bleiben symbolisch (`Sym("loop")`, `BinOp(...)`).
3. **Backend:** Inlining, unbenutzte Funktionen entfernen, Startsprung zu `main`, Layout mit Relaxation (kurz/lang), Marken auflösen, kodieren, Dateien schreiben.

Der Compiler erzeugt also entweder Assembler-Text oder direkt Move-IR-Objekte. Beides landet im selben
Backend, und `tta.asm` kann die IR jederzeit wieder als Text ausgeben (`ir → .s`), etwa zum Debuggen.
