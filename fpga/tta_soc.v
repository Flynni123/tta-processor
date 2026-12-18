/*
 * TTA-Prozessor: Kern mit Block-RAM für Programm und Daten
 * SPDX-License-Identifier: Apache-2.0
 *
 * Grundlage für den DE10-Lite-Wrapper und für die Simulation. Programm- und
 * Datenspeicher sind getrennt und können darum im selben Takt antworten.
 */

`default_nettype none

module tta_soc #(
    parameter NUM_REGS   = 6,
    parameter IMEM_BITS  = 12,           // 4096 Befehle
    parameter DMEM_BITS  = 12,           // 4096 Datenworte
    parameter IMEM_LAT   = 1,
    parameter DMEM_LAT   = 1,
    parameter IMEM_INIT  = "",           // .hex des Assemblers
    parameter DMEM_INIT  = ""            // .dhex des Assemblers
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [6:0] in_pins,
    output wire [6:0] out_pins,
    input  wire       uart_rx,
    output wire       uart_tx
);

  wire        imem_req, imem_rvalid;
  wire [15:0] imem_addr, imem_rdata;
  wire        dmem_req, dmem_we, dmem_ack;
  wire [15:0] dmem_addr, dmem_wdata, dmem_rdata;

  tta_core #(.NUM_REGS(NUM_REGS)) core (
      .clk(clk), .rst_n(rst_n),
      .imem_req(imem_req), .imem_addr(imem_addr),
      .imem_rvalid(imem_rvalid), .imem_rdata(imem_rdata),
      .dmem_req(dmem_req), .dmem_we(dmem_we), .dmem_addr(dmem_addr),
      .dmem_wdata(dmem_wdata), .dmem_ack(dmem_ack), .dmem_rdata(dmem_rdata),
      .in_pins(in_pins), .out_pins(out_pins),
      .uart_rx(uart_rx), .uart_tx(uart_tx)
  );

  tta_bram #(.ADDR_BITS(IMEM_BITS), .LATENCY(IMEM_LAT),
             .INIT_FILE(IMEM_INIT), .PLUSARG("imem")) imem (
      .clk(clk), .rst_n(rst_n),
      .req(imem_req), .we(1'b0), .addr(imem_addr), .wdata(16'd0),
      .ack(imem_rvalid), .rdata(imem_rdata)
  );

  tta_bram #(.ADDR_BITS(DMEM_BITS), .LATENCY(DMEM_LAT),
             .INIT_FILE(DMEM_INIT), .PLUSARG("dmem")) dmem (
      .clk(clk), .rst_n(rst_n),
      .req(dmem_req), .we(dmem_we), .addr(dmem_addr), .wdata(dmem_wdata),
      .ack(dmem_ack), .rdata(dmem_rdata)
  );

endmodule
