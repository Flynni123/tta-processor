`default_nettype none
`timescale 1ns / 1ps

/* Testbench für den Kern mit Block-RAM (tta_soc). Wird von test_core.py gesteuert.
   Die Speicher fassen hier 64K Worte, wie im Emulator. */
module tb_soc #(
    parameter IMEM_LAT = 1,
    parameter DMEM_LAT = 1
) ();

  reg       clk = 1'b0;
  reg       rst_n = 1'b0;
  reg [6:0] in_pins = 7'd0;
  reg       uart_rx = 1'b1;
  wire [6:0] out_pins;
  wire      uart_tx;

  tta_soc #(
      .IMEM_BITS(16), .DMEM_BITS(16),
      .IMEM_LAT(IMEM_LAT), .DMEM_LAT(DMEM_LAT)
  ) soc (
      .clk(clk), .rst_n(rst_n),
      .in_pins(in_pins), .out_pins(out_pins),
      .uart_rx(uart_rx), .uart_tx(uart_tx)
  );

  // Architekturzustand zum Vergleichen mit dem Emulator
  wire        exec   = soc.core.exec;
  wire [15:0] pc     = soc.core.u_pc.pc;
  wire [15:0] r0     = soc.core.u_regs.regs[0];
  wire [15:0] r1     = soc.core.u_regs.regs[1];
  wire [15:0] r2     = soc.core.u_regs.regs[2];
  wire [15:0] r3     = soc.core.u_regs.regs[3];
  wire [15:0] r4     = soc.core.u_regs.regs[4];
  wire [15:0] r5     = soc.core.u_regs.regs[5];
  wire [15:0] alu_a  = soc.core.u_alu.a;
  wire [15:0] alu_r  = soc.core.u_alu.r;
  wire        flag   = soc.core.u_alu.flag;
  wire [15:0] lsu_r  = soc.core.u_lsu.r;
  wire [15:0] lsu_addr = soc.core.u_lsu.addr;
  wire [15:0] ra     = soc.core.u_pc.ra;
  wire [15:0] uart_div = soc.core.u_uart.div;

  // halt = i-Move, der auf sich selbst springt (wie im Emulator)
  reg halted = 1'b0;
  always @(posedge clk)
    if (!rst_n) halted <= 1'b0;
    else if (exec && soc.core.ins[15] && soc.core.pc_next == pc) halted <= 1'b1;

  initial begin
    if ($test$plusargs("dump")) begin
      $dumpfile("tb_soc.fst");
      $dumpvars(0, tb_soc);
    end
  end

endmodule
