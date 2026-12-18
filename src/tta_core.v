/*
 * TTA-Prozessor: Kern (ISA-Entwurf v0.1)
 * SPDX-License-Identifier: Apache-2.0
 *
 * Ein Befehl: move. Der Kern holt ein 16-Bit-Wort, liest den Quellport bzw. die
 * Konstante und schreibt den Wert in einen Zielport. Alle Zustände werden am Ende
 * des Takts übernommen, der nächste Befehl sieht bereits das Ergebnis.
 *
 * Die Portnummern stehen nur in dieser Datei (Spiegel von sw/tta/isa.py).
 *
 * Speicherschnittstellen (Befehle und Daten getrennt, jeweils eine offene Anfrage):
 *   - *_req ist ein Ein-Takt-Puls mit gültiger Adresse (und Daten beim Schreiben).
 *   - Der Speicher muss eine Anfrage annehmen, sobald an diesem Port keine offen ist.
 *   - Die Antwort (imem_rvalid bzw. dmem_ack, Ein-Takt-Puls mit Daten) kommt frühestens
 *     im Takt nach der Anfrage. Block-RAM antwortet genau einen Takt später, dann läuft
 *     ein Move pro Takt; langsamere Speicher (QSPI) halten den Kern einfach an.
 */

`default_nettype none

module tta_core #(
    parameter NUM_REGS = 6              // höchstens 6, Quellport 6 ist UART.OF
) (
    input  wire        clk,
    input  wire        rst_n,

    // Befehlsspeicher
    output wire        imem_req,
    output wire [15:0] imem_addr,
    input  wire        imem_rvalid,
    input  wire [15:0] imem_rdata,

    // Datenspeicher
    output wire        dmem_req,
    output wire        dmem_we,
    output wire [15:0] dmem_addr,
    output wire [15:0] dmem_wdata,
    input  wire        dmem_ack,
    input  wire [15:0] dmem_rdata,

    // Pins
    input  wire [6:0]  in_pins,
    output wire [6:0]  out_pins,
    input  wire        uart_rx,
    output wire        uart_tx
);

  // --- Portnummern ----------------------------------------------------------
  localparam [5:0] D_ALU_A    = 6'd8,  D_ALU_ADD = 6'd9,  D_CMP_LTU  = 6'd18,
                   D_LSU_ADDR = 6'd19, D_LSU_LD  = 6'd20, D_LSU_ST   = 6'd21,
                   D_OUT      = 6'd22, D_PC_JMP  = 6'd23, D_PC_JR    = 6'd24,
                   D_PC_JT    = 6'd25, D_PC_JF   = 6'd26, D_PC_CALL  = 6'd27,
                   D_IMMH     = 6'd28, D_UART_TX = 6'd29, D_UART_DIV = 6'd30;

  localparam [5:0] S_UART_OF  = 6'd6,  S_ALU_R   = 6'd8,  S_FLAG     = 6'd9,
                   S_LSU_R    = 6'd10, S_IN      = 6'd11, S_PC_RA    = 6'd12,
                   S_ZERO     = 6'd13, S_UART_RX = 6'd14, S_UART_STAT = 6'd15;

  // --- Befehlsholung und Anhalten ---------------------------------------------
  reg        boot;      // erster Takt nach Reset: Befehl an Adresse 0 anfordern
  reg [15:0] ir;        // Befehl, der ankam, während der Kern noch auf die LSU wartet
  reg        ir_full;

  wire        lsu_busy;
  wire        ins_avail = ir_full | imem_rvalid;
  wire [15:0] ins       = ir_full ? ir : imem_rdata;
  // Ausführen, sobald ein Befehl da ist und kein Speicherzugriff mehr offen ist.
  // Kommt dmem_ack in diesem Takt, ist der Zugriff fertig (LSU.R wird durchgereicht).
  wire        exec      = ~boot & ins_avail & (~lsu_busy | dmem_ack);

  always @(posedge clk) begin
    if (!rst_n) begin
      boot    <= 1'b1;
      ir      <= 16'd0;
      ir_full <= 1'b0;
    end else begin
      boot <= 1'b0;
      if (exec)
        ir_full <= 1'b0;
      else if (imem_rvalid) begin
        ir      <= imem_rdata;
        ir_full <= 1'b1;
      end
    end
  end

  // --- Dekodierung --------------------------------------------------------------
  wire       is_i      = ins[15];
  wire [5:0] dst       = is_i ? {1'b0, ins[14:10]} : ins[5:0];
  wire [5:0] src       = ins[11:6];
  wire       guard_en  = ~is_i & ins[13];
  wire       guard_val = ins[12];   // Bit 14 ist reserviert und wird ignoriert

  wire flag;
  wire skip     = guard_en & (flag != guard_val);
  wire immh_set = is_i & (dst == D_IMMH);

  // IMMH-Präfix: 6 obere Bits für den direkt folgenden i-Move
  reg [5:0] immh;
  reg       immh_valid;
  always @(posedge clk) begin
    if (!rst_n) begin
      immh       <= 6'd0;
      immh_valid <= 1'b0;
    end else if (exec) begin
      // Jeder ausgeführte Befehl verbraucht oder verwirft das Präfix (auch ein
      // r-Move, dessen Guard nicht zutrifft); nur ein i-Move nach IMMH setzt es.
      immh_valid <= immh_set;
      if (immh_set) immh <= ins[5:0];
    end
  end

  wire [15:0] imm_val = immh_valid ? {immh, ins[9:0]} : {{6{ins[9]}}, ins[9:0]};

  wire do_read  = exec & ~is_i & ~skip;              // Quellport wird gelesen
  wire do_write = exec & ~skip & ~immh_set;          // Zielport wird beschrieben

  // --- Quellports -------------------------------------------------------------
  wire [15:0] reg_rdata, alu_r, lsu_r, pc_ra;
  wire [6:0]  in_val;
  wire        uart_of, uart_tx_busy, uart_rx_avail;
  wire [7:0]  uart_rx_data;

  reg [15:0] src_val;
  always @(*) begin
    if (src < NUM_REGS)
      src_val = reg_rdata;
    else case (src)
      S_UART_OF:   src_val = {15'd0, uart_of};
      S_ALU_R:     src_val = alu_r;
      S_FLAG:      src_val = {15'd0, flag};
      S_LSU_R:     src_val = lsu_r;
      S_IN:        src_val = {9'd0, in_val};
      S_PC_RA:     src_val = pc_ra;
      S_ZERO:      src_val = 16'd0;
      S_UART_RX:   src_val = uart_rx_avail ? {8'd0, uart_rx_data} : 16'd0;
      S_UART_STAT: src_val = {14'd0, uart_rx_avail, uart_tx_busy};
      default:     src_val = 16'd0;
    endcase
  end

  wire [15:0] value = is_i ? imm_val : src_val;

  // --- Zielports --------------------------------------------------------------
  wire we_reg  = do_write & (dst < NUM_REGS);
  wire we_alua = do_write & (dst == D_ALU_A);
  wire alu_trg = do_write & (dst >= D_ALU_ADD) & (dst <= D_CMP_LTU);
  wire [3:0] alu_op = dst[3:0] - D_ALU_ADD[3:0];   // 9..18 -> 0..9

  wire lsu_wa  = do_write & (dst == D_LSU_ADDR);
  wire lsu_ld  = do_write & (dst == D_LSU_LD);
  wire lsu_st  = do_write & (dst == D_LSU_ST);
  wire we_out  = do_write & (dst == D_OUT);
  wire pc_jmp  = do_write & (dst == D_PC_JMP);
  wire pc_jr   = do_write & (dst == D_PC_JR);
  wire pc_jt   = do_write & (dst == D_PC_JT);
  wire pc_jf   = do_write & (dst == D_PC_JF);
  wire pc_call = do_write & (dst == D_PC_CALL);
  wire tx_we   = do_write & (dst == D_UART_TX);
  wire div_we  = do_write & (dst == D_UART_DIV);
  wire rx_pop  = do_read  & (src == S_UART_RX);

  // --- Einheiten --------------------------------------------------------------
  tta_regfile #(.NUM_REGS(NUM_REGS)) u_regs (
      .clk(clk), .rst_n(rst_n),
      .raddr(src[2:0]), .rdata(reg_rdata),
      .we(we_reg), .waddr(dst[2:0]), .wdata(value)
  );

  tta_alu u_alu (
      .clk(clk), .rst_n(rst_n),
      .we_a(we_alua), .trigger(alu_trg), .op(alu_op), .b(value),
      .r(alu_r), .flag(flag)
  );

  tta_lsu u_lsu (
      .clk(clk), .rst_n(rst_n),
      .we_addr(lsu_wa), .ld(lsu_ld), .st(lsu_st), .value(value),
      .r(lsu_r), .busy(lsu_busy),
      .dmem_req(dmem_req), .dmem_we(dmem_we), .dmem_addr(dmem_addr),
      .dmem_wdata(dmem_wdata), .dmem_ack(dmem_ack), .dmem_rdata(dmem_rdata)
  );

  tta_io u_io (
      .clk(clk), .rst_n(rst_n),
      .we_out(we_out), .value(value),
      .in_pins(in_pins), .in_val(in_val), .out_pins(out_pins)
  );

  tta_uart u_uart (
      .clk(clk), .rst_n(rst_n),
      .div_we(div_we), .tx_we(tx_we), .value(value), .rx_pop(rx_pop),
      .tx_busy(uart_tx_busy), .rx_avail(uart_rx_avail), .rx_full(uart_of),
      .rx_data(uart_rx_data),
      .rx(uart_rx), .tx(uart_tx)
  );

  wire [15:0] pc_next;
  tta_pc u_pc (
      .clk(clk), .rst_n(rst_n),
      .exec(exec), .jmp(pc_jmp), .jr(pc_jr), .jt(pc_jt), .jf(pc_jf), .call(pc_call),
      .value(value), .flag(flag),
      .pc(), .pc_next(pc_next), .ra(pc_ra)
  );

  // Nächsten Befehl anfordern: nach Reset Adresse 0, sonst mit jedem ausgeführten Befehl.
  // Während Reset wird nichts angefordert, damit keine alte Antwort hereinkommt.
  assign imem_req  = rst_n & (boot | exec);
  assign imem_addr = boot ? 16'd0 : pc_next;

endmodule
