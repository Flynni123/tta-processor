/*
 * TTA-Prozessor: ALU und Vergleiche
 * SPDX-License-Identifier: Apache-2.0
 *
 * ALU.A speichert den ersten Operanden. Ein Schreiben auf einen Trigger-Port liefert
 * B und startet die Operation; das Ergebnis steht ab dem nächsten Takt an ALU.R bzw.
 * FLAG. Vergleiche ändern nur FLAG, die übrigen Operationen nur R.
 *
 * op: 0 ADD, 1 SUB, 2 AND, 3 OR, 4 XOR, 5 SHL, 6 SHR, 7 EQ, 8 LT, 9 LTU
 */

`default_nettype none

module tta_alu (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        we_a,
    input  wire        trigger,
    input  wire [3:0]  op,
    input  wire [15:0] b,
    output reg  [15:0] r,
    output reg         flag
);

  localparam [3:0] OP_ADD = 4'd0, OP_SUB = 4'd1, OP_AND = 4'd2, OP_OR  = 4'd3,
                   OP_XOR = 4'd4, OP_SHL = 4'd5, OP_SHR = 4'd6, OP_EQ  = 4'd7,
                   OP_LT  = 4'd8, OP_LTU = 4'd9;

  reg [15:0] a;

  // Ein Addierer für ADD, SUB und alle Vergleiche: A + B bzw. A + ~B + 1
  wire        sub  = (op != OP_ADD);
  wire [16:0] sum  = {1'b0, a} + {1'b0, sub ? ~b : b} + {16'd0, sub};
  wire        ltu  = ~sum[16];                          // Borgen: A < B vorzeichenlos
  wire        lt   = (a[15] ^ b[15]) ? a[15] : ltu;     // vorzeichenbehaftet
  wire        eq   = (sum[15:0] == 16'd0);

  reg [15:0] res;
  always @(*) begin
    case (op)
      OP_ADD, OP_SUB: res = sum[15:0];
      OP_AND:         res = a & b;
      OP_OR:          res = a | b;
      OP_XOR:         res = a ^ b;
      OP_SHL:         res = a << b[3:0];
      OP_SHR:         res = a >> b[3:0];
      default:        res = r;
    endcase
  end

  wire is_cmp = (op == OP_EQ) | (op == OP_LT) | (op == OP_LTU);

  always @(posedge clk) begin
    if (!rst_n) begin
      a    <= 16'd0;
      r    <= 16'd0;
      flag <= 1'b0;
    end else begin
      if (we_a) a <= b;
      if (trigger) begin
        if (is_cmp)
          flag <= (op == OP_EQ) ? eq : (op == OP_LT) ? lt : ltu;
        else
          r <= res;
      end
    end
  end

endmodule
