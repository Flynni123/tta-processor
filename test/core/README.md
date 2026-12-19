# Kern-Tests gegen den Emulator

```bash
source ../../.venv/bin/activate
pytest -v test_runner.py                 # alle Speicherlatenzen
pytest -v test_runner.py -k lat1-1       # nur Block-RAM-Timing
TTA_SEED=7 pytest test_runner.py         # andere Zufallsprogramme
```

`test_runner.py` baut `tb_soc.v` (Kern + Block-RAM, 64K Worte) für die Latenzen
1/1, 3/1, 1/4 und 5/7 (Programm/Daten) und startet `test_core.py`:

- Beispielprogramme aus `sw/examples` und gezielte Tests (Guard, IMMH, Sprünge, ALU-Grenzwerte,
  IN, UART-Queue-Überlauf) sowie 25 Zufallsprogramme mit je 300 Moves.
- Vor jedem ausgeführten Befehl wird der Architekturzustand mit dem Python-Emulator verglichen.
  Bei Latenz 1/1 muss der Kern zusätzlich einen Move pro Takt schaffen, dann stimmt auch das
  UART-Timing taktgenau.
- UART TX wird am Pin mitgeschnitten, RX am Pin eingespeist.

Zusätzlich läuft `test_tt_top`: derselbe Testsatz über den Tiny-Tapeout-Top `tt_um_flynni123_tta`
mit SPI-Controller, gegen Verhaltensmodelle von Flash (CS0) und PSRAM (CS1) aus `spi_mem_model.v`
(Takt 50 MHz, 10 Zufallsprogramme; `TTA_RANDOM_N` ändert die Zahl). `tb_tt.v` prüft nebenbei,
dass nie zwei Chip-Selects gleichzeitig aktiv sind.

Mit `TTA_DUMP=1` schreibt die Testbench `tb_soc.fst` (hier im Ordner) für Surfer.
