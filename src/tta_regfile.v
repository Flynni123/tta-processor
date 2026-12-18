/*
 * TTA-Prozessor: Register-File R0..R(NUM_REGS-1), je 16 Bit
 * SPDX-License-Identifier: Apache-2.0
 *
 * Ein kombinatorischer Leseport, ein Schreibport. Schreiben hat keinen Seiteneffekt.
 */

`default_nettype none

module tta_regfile #(
    parameter NUM_REGS = 6
) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire [2:0]  raddr,
    output wire [15:0] rdata,
    input  wire        we,
    input  wire [2:0]  waddr,
    input  wire [15:0] wdata
);

  // Einzelne Register statt eines Speicherfelds, damit die Synthese genau
  // NUM_REGS x 16 Flipflops anlegt.
  reg [15:0] regs [0:NUM_REGS-1];

  assign rdata = (raddr < NUM_REGS) ? regs[raddr] : 16'd0;

  genvar g;
  generate
    for (g = 0; g < NUM_REGS; g = g + 1) begin : gen_reg
      always @(posedge clk) begin
        if (!rst_n)
          regs[g] <= 16'd0;
        else if (we && waddr == g)
          regs[g] <= wdata;
      end
    end
  endgenerate

endmodule
