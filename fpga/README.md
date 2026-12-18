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
Das Programm steckt im Bitstream; nach jedem neuen `build_program.sh` neu kompilieren.

### Windows-Rechner (x86)

1. Quartus Prime Lite für Windows installieren, im Installer nur MAX 10 auswählen.
2. USB-Blaster-Treiber: Board anschließen, im Geräte-Manager das unbekannte Gerät
   „USB-Blaster“ → Treiber aktualisieren → Ordner `quartus\drivers` im Quartus-Installationsordner.
3. Programm assemblieren (Git Bash: `./build_program.sh …`, Python 3 nötig) oder `build/` vom Mac kopieren.
4. `tta_de10lite.qpf` öffnen, *Start Compilation*, dann *Tools → Programmer*: Hardware Setup
   USB-Blaster, Modus JTAG, `output_files/tta_de10lite.sof` hinzufügen, *Start*.
5. UART: Adapter wie unten verdrahten, COM-Port im Geräte-Manager ablesen, mit PuTTY
   (Serial, COMx, 115200) verbinden.

### Mac mit Apple Silicon

Quartus gibt es nur für Windows und Linux auf x86. Bewährter Weg:

1. Windows 11 ARM in einer VM (Parallels oder UTM), darin Quartus Prime Lite (Windows)
   mit MAX-10-Gerätedatei installieren. Das Repo über den freigegebenen Mac-Ordner öffnen.
2. `build_program.sh` auf dem Mac ausführen, in der VM kompilieren.
3. In der VM eine SVF-Datei erzeugen:
   `quartus_cpf -c -q 12.0MHz -g 3.3 -n p output_files/tta_de10lite.sof tta_de10lite.svf`
4. Auf dem Mac laden (der USB-Blaster-Treiber unter Windows ARM ist unzuverlässig):
   `brew install openfpgaloader`, dann `openFPGALoader -c usb-blaster tta_de10lite.svf`

Die `.sof`/`.svf` landet nur im SRAM des FPGAs und ist nach dem Ausschalten weg.

### UART am Mac

3,3-V-USB-UART-Adapter (FT232, CP2102 oder CH340), **nicht** VCC/5 V anschließen:

| Adapter | DE10-Lite JP1 |
| --- | --- |
| RXD | Pin 1 (GPIO 0, TX des Prozessors) |
| TXD | Pin 2 (GPIO 1, RX des Prozessors) |
| GND | Pin 12 |

```bash
ls /dev/cu.*                                 # z. B. /dev/cu.usbserial-A10K1234
screen /dev/cu.usbserial-A10K1234 115200     # beenden: Ctrl-A, dann K, dann y
```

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
