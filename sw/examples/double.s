; Unterprogramm und inline-Funktion: R0 verdoppeln
.func double
        R0      -> ALU.A
        R0      -> ALU.ADD
        ALU.R   -> R0
        ret
.endfunc

.func double_inline inline
        R0      -> ALU.A
        R0      -> ALU.ADD
        ALU.R   -> R0
        ret
.endfunc

.func unused                   ; wird entfernt (kein keep, kein Aufruf)
        ret
.endfunc

.func main
        #0x1234 -> R0          ; lange Konstante: IMMH + i-Move
        call double            ; R0 = 0x2468
        R0      -> R1
        #5      -> R0
        call double_inline     ; R0 = 10, ohne Sprung
        R0      -> OUT
        halt
.endfunc
