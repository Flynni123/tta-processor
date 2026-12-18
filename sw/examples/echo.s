; UART-Echo: jedes empfangene Byte zurücksenden, bei '.' anhalten
.func main
        #433      -> UART.DIV
poll:   UART.STAT -> ALU.A
        #2        -> ALU.AND   ; Bit 1 = Empfangs-Queue nicht leer
        ALU.R     -> ALU.A
        #0        -> CMP.EQ
        poll      -> PC.JT
        UART.RX   -> R1
txwait: UART.STAT -> ALU.A
        #1        -> ALU.AND
        ALU.R     -> ALU.A
        #0        -> CMP.EQ
        txwait    -> PC.JF
        R1        -> UART.TX
        R1        -> ALU.A
        #'.'      -> CMP.EQ
        poll      -> PC.JF
        halt
.endfunc
