; "Hallo, TTA!" über die UART senden (115200 Baud bei 50 MHz)
        .data
msg:    .asciz "Hallo, TTA!\n"

        .text
.func putc                     ; Byte in R1 senden
wait:   UART.STAT -> ALU.A
        #1      -> ALU.AND     ; Bit 0 = TX beschäftigt
        ALU.R   -> ALU.A
        #0      -> CMP.EQ
        wait    -> PC.JF       ; noch beschäftigt: warten
        R1      -> UART.TX
        ret
.endfunc

.func main
        #433    -> UART.DIV
        msg     -> R0          ; Datenadresse des Strings
next:   R0      -> LSU.LD
        LSU.R   -> R1
        R1      -> ALU.A
        #0      -> CMP.EQ
        done    -> PC.JT       ; Nullbyte: fertig
        call putc
        R0      -> ALU.A
        #1      -> ALU.ADD
        ALU.R   -> R0
        next    -> PC.JR
done:   halt
.endfunc
