; Zähler 0 bis 9 auf den Ausgang, dann von vorn (Beispiel aus dem ISA-Entwurf)
        .equ   LIMIT, 10

main:
start:  #0      -> R0
loop:   R0      -> OUT
        R0      -> ALU.A
        #1      -> ALU.ADD     ; ALU.R = R0 + 1
        ALU.R   -> R0
        R0      -> ALU.A
        #LIMIT  -> CMP.LT      ; FLAG = R0 < 10
        loop    -> PC.JT       ; wird zu #-6
        start   -> PC.JR       ; wird zu #-8
