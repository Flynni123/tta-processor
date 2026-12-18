/*
 * TTA-Prozessor auf dem Terasic DE10-Lite (MAX 10, 10M50DAF484C7G)
 * SPDX-License-Identifier: Apache-2.0
 *
 *   MAX10_CLK1_50   Systemtakt 50 MHz
 *   KEY[0]          Reset (gedrückt = Reset)
 *   SW[6:0]         IN[6:0]
 *   LEDR[6:0]       OUT[6:0]
 *   LEDR[9]         leuchtet, solange Reset aktiv ist
 *   HEX1:HEX0       OUT als Hexzahl, HEX5..HEX2 aus
 *   GPIO[0] (JP1-1) UART TX  -> RX eines USB-UART-Adapters (3,3 V)
 *   GPIO[1] (JP1-2) UART RX  <- TX des Adapters
 *
 * Programm und Datenspeicher kommen beim Kompilieren aus build/prog.hex und
 * build/prog.dhex (siehe build_program.sh).
 */

`default_nettype none

module de10lite_top (
    input  wire        MAX10_CLK1_50,
    input  wire [1:0]  KEY,
    input  wire [9:0]  SW,
    output wire [9:0]  LEDR,
    output wire [7:0]  HEX0,
    output wire [7:0]  HEX1,
    output wire [7:0]  HEX2,
    output wire [7:0]  HEX3,
    output wire [7:0]  HEX4,
    output wire [7:0]  HEX5,
    inout  wire [35:0] GPIO
);

  parameter IMEM_INIT = "build/prog.hex";
  parameter DMEM_INIT = "build/prog.dhex";

  wire clk = MAX10_CLK1_50;

  // Reset: Taster einsynchronisieren, nach dem Einschalten 16 Takte halten
  reg [1:0] key_s = 2'b00;
  reg [3:0] por   = 4'd0;
  always @(posedge clk) begin
    key_s <= {key_s[0], KEY[0]};
    if (!key_s[1])        por <= 4'd0;
    else if (por != 4'hF) por <= por + 4'd1;
  end
  wire rst_n = (por == 4'hF);

  wire [6:0] out_pins;
  wire       uart_tx;

  tta_soc #(
      .IMEM_BITS(13), .DMEM_BITS(13),     // je 8192 Worte Block-RAM
      .IMEM_INIT(IMEM_INIT), .DMEM_INIT(DMEM_INIT)
  ) soc (
      .clk(clk), .rst_n(rst_n),
      .in_pins(SW[6:0]), .out_pins(out_pins),
      .uart_rx(GPIO[1]), .uart_tx(uart_tx)
  );

  assign GPIO[0]    = uart_tx;
  assign GPIO[35:1] = {35{1'bz}};

  assign LEDR = {~rst_n, 2'b00, out_pins};

  function [7:0] seg7;   // aktiv low, Bit 0..6 = Segment a..g, Bit 7 = Punkt
    input [3:0] v;
    case (v)
      4'h0: seg7 = 8'b1100_0000;  4'h1: seg7 = 8'b1111_1001;
      4'h2: seg7 = 8'b1010_0100;  4'h3: seg7 = 8'b1011_0000;
      4'h4: seg7 = 8'b1001_1001;  4'h5: seg7 = 8'b1001_0010;
      4'h6: seg7 = 8'b1000_0010;  4'h7: seg7 = 8'b1111_1000;
      4'h8: seg7 = 8'b1000_0000;  4'h9: seg7 = 8'b1001_0000;
      4'hA: seg7 = 8'b1000_1000;  4'hB: seg7 = 8'b1000_0011;
      4'hC: seg7 = 8'b1100_0110;  4'hD: seg7 = 8'b1010_0001;
      4'hE: seg7 = 8'b1000_0110;  default: seg7 = 8'b1000_1110;
    endcase
  endfunction

  assign HEX0 = seg7(out_pins[3:0]);
  assign HEX1 = seg7({1'b0, out_pins[6:4]});
  assign HEX2 = 8'hFF;
  assign HEX3 = 8'hFF;
  assign HEX4 = 8'hFF;
  assign HEX5 = 8'hFF;

  wire _unused = &{KEY[1], SW[9:7], GPIO[35:2], 1'b0};

endmodule
