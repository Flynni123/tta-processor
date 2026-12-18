# FPGA und Simulation

| Datei | Inhalt |
| --- | --- |
| `tta_bram.v` | Block-RAM mit der Speicherschnittstelle des Kerns (`req`/`ack`), Init per `$readmemh`, `LATENCY` für langsamen Speicher |
| `tta_soc.v` | Kern + Programm-RAM + Daten-RAM |
| `de10lite/` | Quartus-Projekt für das Terasic DE10-Lite |

## DE10-Lite

```bash
cd fpga/de10lite
./build_program.sh                              # switches.s: SW0–6 -> LEDR0–6 und HEX1:HEX0
./build_program.sh ../../sw/examples/hello.s    # oder ein anderes Programm
```

Danach `tta_de10lite.qpf` in Quartus öffnen, kompilieren und per USB-Blaster laden.
Das Programm steckt im Bitstream; nach jedem neuen `build_program.sh` neu kompilieren
(oder in Quartus *Update Memory Initialization File* und nur den Assembler laufen lassen).

| Board | Funktion |
| --- | --- |
| KEY0 | Reset |
| SW0–SW6 | IN[6:0] |
| LEDR0–LEDR6, HEX1:HEX0 | OUT[6:0] |
| LEDR9 | Reset aktiv |
| GPIO 0 (JP1 Pin 1) | UART TX → RX eines 3,3-V-USB-UART-Adapters |
| GPIO 1 (JP1 Pin 2) | UART RX ← TX des Adapters; GND z. B. JP1 Pin 12 |

Takt 50 MHz, also 115200 Baud mit `UART.DIV = 433`. Programm- und Datenspeicher haben
je 8192 Worte.
