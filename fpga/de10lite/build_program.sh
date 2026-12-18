#!/bin/sh
# Assembliert ein Programm nach build/prog.hex und build/prog.dhex, die Quartus
# beim Kompilieren in den Block-RAM lädt. Ohne Argument: switches.s
#   ./build_program.sh ../../sw/examples/hello.s
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$(cd "$(dirname "${1:-$HERE/switches.s}")" && pwd)/$(basename "${1:-switches.s}")
mkdir -p "$HERE/build"
rm -f "$HERE/build/prog.dhex"
(cd "$HERE/../../sw" && python3 -m tta asm "$SRC" -o "$HERE/build/prog")
# Ohne .data schreibt der Assembler keine .dhex; Quartus braucht aber die Datei.
[ -f "$HERE/build/prog.dhex" ] || echo 0000 > "$HERE/build/prog.dhex"
echo "Programm: $SRC -> $HERE/build/prog.hex"
