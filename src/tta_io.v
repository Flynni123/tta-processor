/*
 * TTA-Prozessor: IO-Einheit (OUT, IN), je 7 Bit
 * SPDX-License-Identifier: Apache-2.0
 *
 * OUT hält die unteren 7 Bit des zuletzt geschriebenen Werts. IN wird über zwei
 * Flipflops einsynchronisiert, ein Pinwechsel ist also zwei Takte später sichtbar.
 * Der Synchronisierer läuft auch während Reset, damit IN gleich danach stimmt.
 */

`default_nettype none

module tta_io (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        we_out,
    input  wire [15:0] value,
    input  wire [6:0]  in_pins,
    output wire [6:0]  in_val,
    output reg  [6:0]  out_pins
);

  reg [6:0] in_s1, in_s2;
  assign in_val = in_s2;

  always @(posedge clk) begin
    in_s1 <= in_pins;
    in_s2 <= in_s1;
  end

  always @(posedge clk) begin
    if (!rst_n)      out_pins <= 7'd0;
    else if (we_out) out_pins <= value[6:0];
  end

endmodule
