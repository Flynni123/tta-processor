`default_nettype none
`timescale 1ns / 1ps

/* Testbench für den Tiny-Tapeout-Top mit SPI-Flash (CS0) und SPI-PSRAM (CS1).
   Bietet dieselben Signale wie tb_soc, damit test_core.py beide steuern kann. */
module tb_tt ();

  reg       clk = 1'b0;
  reg       rst_n = 1'b0;
  reg [6:0] in_pins = 7'd0;
  reg       uart_rx = 1'b1;
  wire [7:0] uo_out, uio_out, uio_oe;
  wire [6:0] out_pins = {uo_out[7:5], uo_out[3:0]};
  wire       uart_tx  = uo_out[4];

  wire miso_flash, miso_psram;
  wire cs0_n = uio_out[0], cs1_n = uio_out[6], cs2_n = uio_out[7];
  wire sck   = uio_out[3], mosi  = uio_out[1];
  // MISO ist nur bei ausgewähltem Speicher definiert
  wire miso  = !cs0_n ? miso_flash : !cs1_n ? miso_psram : 1'bx;

  tt_um_flynni123_tta #(.STARTUP(8)) user_project (
      .ui_in({in_pins[6:3], uart_rx, in_pins[2:0]}),
      .uo_out(uo_out),
      .uio_in({5'b0, miso, 2'b0}),
      .uio_out(uio_out),
      .uio_oe(uio_oe),
      .ena(1'b1),
      .clk(clk),
      .rst_n(rst_n)
  );

  spi_mem_model flash (.cs_n(cs0_n), .sck(sck), .mosi(mosi), .miso(miso_flash));
  spi_mem_model psram (.cs_n(cs1_n), .sck(sck), .mosi(mosi), .miso(miso_psram));

  // Architekturzustand zum Vergleichen mit dem Emulator
  wire        exec     = user_project.core.exec;
  wire [15:0] pc       = user_project.core.u_pc.pc;
  wire [15:0] r0       = user_project.core.u_regs.regs[0];
  wire [15:0] r1       = user_project.core.u_regs.regs[1];
  wire [15:0] r2       = user_project.core.u_regs.regs[2];
  wire [15:0] r3       = user_project.core.u_regs.regs[3];
  wire [15:0] r4       = user_project.core.u_regs.regs[4];
  wire [15:0] r5       = user_project.core.u_regs.regs[5];
  wire [15:0] alu_a    = user_project.core.u_alu.a;
  wire [15:0] alu_r    = user_project.core.u_alu.r;
  wire        flag     = user_project.core.u_alu.flag;
  wire [15:0] lsu_r    = user_project.core.u_lsu.r;
  wire [15:0] lsu_addr = user_project.core.u_lsu.addr;
  wire [15:0] ra       = user_project.core.u_pc.ra;
  wire [15:0] uart_div = user_project.core.u_uart.div;

  reg halted = 1'b0;
  always @(posedge clk)
    if (!rst_n) halted <= 1'b0;
    else if (exec && user_project.core.ins[15] && user_project.core.pc_next == pc) halted <= 1'b1;

  // Bus-Regeln prüfen: nie zwei Chips gleichzeitig, CS2 bleibt aus
  integer bus_errors = 0;
  always @(posedge clk) if (rst_n) begin
    if (!cs0_n && !cs1_n) begin $display("CS0 und CS1 gleichzeitig aktiv"); bus_errors = bus_errors + 1; end
    if (!cs2_n)           begin $display("CS2 aktiv");                     bus_errors = bus_errors + 1; end
    if (uio_oe != 8'b1111_1011) begin $display("uio_oe falsch");           bus_errors = bus_errors + 1; end
  end

  initial begin
    if ($test$plusargs("dump")) begin
      $dumpfile("tb_tt.fst");
      $dumpvars(0, tb_tt);
    end
  end

endmodule
