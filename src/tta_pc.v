/*
 * TTA-Prozessor: Sprungeinheit
 * SPDX-License-Identifier: Apache-2.0
 *
 * pc ist die Adresse des Befehls, der gerade ausgeführt wird bzw. auf den der Kern
 * wartet. Relative Sprünge zählen ab dieser Adresse. Ohne Sprung geht es mit pc + 1
 * weiter. Der Sprung wirkt ab dem nächsten Befehl, ohne Delay-Slot.
 */

`default_nettype none

module tta_pc (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        exec,
    input  wire        jmp,
    input  wire        jr,
    input  wire        jt,
    input  wire        jf,
    input  wire        call,
    input  wire [15:0] value,
    input  wire        flag,
    output reg  [15:0] pc,
    output wire [15:0] pc_next,
    output reg  [15:0] ra
);

  wire [15:0] seq    = pc + 16'd1;
  wire [15:0] target = pc + value;
  wire        rel    = jr | call | (jt & flag) | (jf & ~flag);

  assign pc_next = jmp ? value : rel ? target : seq;

  always @(posedge clk) begin
    if (!rst_n) begin
      pc <= 16'd0;
      ra <= 16'd0;
    end else if (exec) begin
      pc <= pc_next;
      if (call) ra <= seq;
    end
  end

endmodule
