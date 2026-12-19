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
 * Programm und Daten kommen über tta_spi_mem vom QSPI-Pmod (vorerst SPI, 1 Bit/Takt).
 */

`default_nettype none

module tt_um_flynni123_tta #(
    parameter HALF    = 2,      // SCK = clk / (2 * HALF)
    parameter STARTUP = 8192    // Wartezeit nach Reset (PSRAM)
) (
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

  // --- SPI-Speichercontroller: Flash (Programm) an CS0, PSRAM (Daten) an CS1 --------
  wire cs0_n, cs1_n, sck, mosi;
  tta_spi_mem #(.HALF(HALF), .STARTUP(STARTUP)) mem (
      .clk(clk), .rst_n(rst_n),
      .imem_req(imem_req), .imem_addr(imem_addr),
      .imem_rvalid(imem_rvalid), .imem_rdata(imem_rdata),
      .dmem_req(dmem_req), .dmem_we(dmem_we), .dmem_addr(dmem_addr),
      .dmem_wdata(dmem_wdata), .dmem_ack(dmem_ack), .dmem_rdata(dmem_rdata),
      .cs0_n(cs0_n), .cs1_n(cs1_n), .sck(sck), .mosi(mosi), .miso(uio_in[2])
  );

  // --- Pins -------------------------------------------------------------------
  assign uo_out = {out_pins[6:4], uart_tx, out_pins[3:0]};   // TX auf uo_out[4]

  // Alles Ausgang außer MISO. SD2/SD3 (WP#/HOLD#) bleiben im SPI-Modus high, CS2 inaktiv.
  assign uio_oe  = 8'b1111_1011;
  assign uio_out = {1'b1, cs1_n, 1'b1, 1'b1, sck, 1'b0, mosi, cs0_n};

  wire _unused = &{ena, uio_in[7:3], uio_in[1:0], 1'b0};

endmodule
