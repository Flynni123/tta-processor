# TTA-Software: Assembler und Emulator

Python ≥ 3.10, keine Abhängigkeiten außer `pytest` für die Tests. Alle Befehle aus dem Ordner `sw/`.

```bash
python -m tta asm examples/hello.s                     # -> examples/build/hello.{hex,bin,lst,dhex}
python -m tta run examples/build/hello.hex             # Emulator lädt die Assembler-Ausgabe (.dhex automatisch)
python -m tta run examples/build/hello.bin             # dasselbe aus dem Flash-Abbild
python -m tta run examples/echo.s --rx "abc." --trace  # Kurzform: erst assemblieren, dann die Dateien laden
python -m tta ir  examples/double.s                    # Move-IR wieder als Text
python -m pytest tests
```

Der Emulator arbeitet nur auf den Ausgabedateien des Assemblers (`.hex` oder `.bin`, dazu `.dhex`), nie auf der
Move-IR. Bei einer `.s`-Datei schreibt `run` zuerst die Dateien nach `build/` und lädt dann genau diese.

Die Grammatik steht in [`docs/assembler.md`](../docs/assembler.md).

| Datei              | Inhalt |
| ------------------ | ------ |
| `tta/isa.py`       | Portnummern und Befehlskodierung, einzige Quelle für alle Werkzeuge |
| `tta/ir.py`        | Move-IR (`Move`, `Label`, `Directive`, `Func`, Ausdrücke) und IR → Text |
| `tta/parser.py`    | Text → Move-IR |
| `tta/assembler.py` | Backend: Funktionen/inline, Startsprung zu `main`, Layout mit Relaxation, Kodierung |
| `tta/emulator.py`  | befehlsgenauer Emulator, ein Move pro Takt |
| `examples/`        | Zähler, Unterprogramm/inline, UART-Hallo, UART-Echo, Tabellensumme |

## Emulator-Verhalten, das der ISA-Entwurf offen lässt

- **Programmende:** Ein i-Move, der auf sich selbst springt (`halt`), beendet die Ausführung. Ohne `halt` läuft
  der Emulator bis `--max-cycles` und endet mit Code 2.
- **Zeit:** Ein Move = ein Takt. Wartezeiten der QSPI-Befehlsholung und der LSU sind noch nicht modelliert.
- **UART:** Ein gesendetes Byte belegt TX für 10 × (DIV + 1) Takte (8N1). Empfangene Bytes kommen im selben
  Abstand an. Schreiben auf TX während „beschäftigt“ verwirft das Byte mit Warnung.
- **UART.RX bei leerer Queue** liefert 0 und gibt eine Warnung aus.
- **Unbelegte Ports** (Quelle 7, Ziele 6, 7, 31) lesen 0 bzw. tun nichts und erzeugen eine Warnung.
- **IMMH** verfällt bei jedem r-Move, auch wenn dessen Guard nicht zutrifft.
