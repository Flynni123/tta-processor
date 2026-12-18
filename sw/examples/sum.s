; Summe einer Tabelle im Datenspeicher, Ergebnis nach R2 und an Adresse 'result'
        .data
table:  .word 3, 1, 4, 1, 5, 9, 2, 6
        .equ  N, $ - table
result: .space 1

        .text
        .alias ptr, R0
        .alias sum, R2
        .alias end, R3
main:   table     -> ptr
        #0        -> sum
        #table + N -> end
loop:   ptr       -> LSU.LD
        sum       -> ALU.A
        LSU.R     -> ALU.ADD
        ALU.R     -> sum
        ptr       -> ALU.A
        #1        -> ALU.ADD
        ALU.R     -> ptr
        ptr       -> ALU.A
        end       -> CMP.LTU
        loop      -> PC.JT
        result    -> LSU.ADDR
        sum       -> LSU.ST
        ?1 sum    -> OUT       ; nie ausgeführt: FLAG ist hier 0
        ?0 sum    -> OUT
        halt
