/*
 * Copyright (c) 2026 Finn Kulling
 * SPDX-License-Identifier: Apache-2.0
 *
 * Tiny-Tapeout-Top des TTA-Prozessors.
 *
 * Pinbelegung (ISA-Entwurf v0.1, TT-Pinout-Empfehlung für den QSPI-Pmod):
 *   uio[0] CS0 Flash    uio[1] SD0/MOSI   uio[2] SD1/MISO   uio[3] SCK
 *   uio[4] SD2          uio[5] SD3        uio[6] CS1 PSRAM  uio[7] CS2 PSRAM B
 *   ui_in[3]  UART RX,  übrige 7 ui_in  = IN[6:0]
 *   uo_out[4] UART TX,  übrige 7 uo_out = OUT[6:0]
 *
 * Der QSPI-Controller fehlt noch. Bis dahin hängt an beiden Speicherports ein
 * Platzhalter, der jeden Befehl als NOP (R0 -> R0) und jedes Datenwort als 0
 * beantwortet, und die Chip-Selects bleiben inaktiv.
 */

`default_nettype none

module tt_um_flynni123_tta (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
    input  wire       ena,      // always 1 when the design is powered, so you can ignore it
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

  wire        imem_req, imem_rvalid;
  wire [15:0] imem_addr, imem_rdata;
  wire        dmem_req, dmem_we, dmem_ack;
  wire [15:0] dmem_addr, dmem_wdata, dmem_rdata;
  wire [6:0]  out_pins;
  wire        uart_tx;

  tta_core #(.NUM_REGS(6)) core (
      .clk(clk), .rst_n(rst_n),
      .imem_req(imem_req), .imem_addr(imem_addr),
      .imem_rvalid(imem_rvalid), .imem_rdata(imem_rdata),
      .dmem_req(dmem_req), .dmem_we(dmem_we), .dmem_addr(dmem_addr),
      .dmem_wdata(dmem_wdata), .dmem_ack(dmem_ack), .dmem_rdata(dmem_rdata),
      .in_pins({ui_in[7:4], ui_in[2:0]}), .out_pins(out_pins),
      .uart_rx(ui_in[3]), .uart_tx(uart_tx)
  );

  // --- Platzhalter-Speicher (wird durch den QSPI-Controller ersetzt) ------------
  reg imem_rvalid_q, dmem_ack_q;
  always @(posedge clk) begin
    if (!rst_n) begin
      imem_rvalid_q <= 1'b0;
      dmem_ack_q    <= 1'b0;
    end else begin
      imem_rvalid_q <= imem_req;
      dmem_ack_q    <= dmem_req;
    end
  end
  assign imem_rvalid = imem_rvalid_q;
  assign imem_rdata  = 16'h0000;   // R0 -> R0
  assign dmem_ack    = dmem_ack_q;
  assign dmem_rdata  = 16'h0000;

  // --- Pins -------------------------------------------------------------------
  assign uo_out = {out_pins[6:4], uart_tx, out_pins[3:0]};   // TX auf uo_out[4]

  // CS0, MOSI, SCK, CS1, CS2 als Ausgang; MISO, SD2, SD3 als Eingang (SPI-Modus)
  assign uio_oe  = 8'b1100_1011;
  assign uio_out = 8'b1100_0001;   // alle Chip-Selects inaktiv (high), SCK/MOSI low

  wire _unused = &{ena, uio_in, imem_addr, dmem_we, dmem_addr, dmem_wdata, 1'b0};

endmodule
