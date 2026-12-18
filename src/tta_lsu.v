/*
 * TTA-Prozessor: Load/Store-Einheit
 * SPDX-License-Identifier: Apache-2.0
 *
 * Laden:     Wert -> LSU.LD ist die Adresse, das Wort steht danach an LSU.R.
 * Speichern: Adresse -> LSU.ADDR, dann Datenwert -> LSU.ST.
 *
 * Solange ein Zugriff offen ist, meldet busy und der Kern hält an. Im Takt von
 * dmem_ack wird das gelesene Wort an r durchgereicht, damit der nächste Befehl es
 * schon sieht (bei Block-RAM also kein zusätzlicher Wartetakt).
 */

`default_nettype none

module tta_lsu (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        we_addr,
    input  wire        ld,
    input  wire        st,
    input  wire [15:0] value,
    output wire [15:0] r,
    output reg         busy,

    output wire        dmem_req,
    output wire        dmem_we,
    output wire [15:0] dmem_addr,
    output wire [15:0] dmem_wdata,
    input  wire        dmem_ack,
    input  wire [15:0] dmem_rdata
);

  reg [15:0] addr;
  reg [15:0] r_q;
  reg        loading;

  assign dmem_req   = ld | st;
  assign dmem_we    = st;
  assign dmem_addr  = ld ? value : addr;
  assign dmem_wdata = value;

  wire load_done = dmem_ack & loading;
  assign r = load_done ? dmem_rdata : r_q;

  always @(posedge clk) begin
    if (!rst_n) begin
      addr    <= 16'd0;
      r_q     <= 16'd0;
      busy    <= 1'b0;
      loading <= 1'b0;
    end else begin
      if (we_addr) addr <= value;
      if (load_done) r_q <= dmem_rdata;
      if (dmem_req) begin
        busy    <= 1'b1;
        loading <= ld;
      end else if (dmem_ack) begin
        busy    <= 1'b0;
        loading <= 1'b0;
      end
    end
  end

endmodule
