/*
 * TTA-Prozessor: Block-RAM mit der Speicherschnittstelle des Kerns
 * SPDX-License-Identifier: Apache-2.0
 *
 * Ersetzt auf dem FPGA und in der Simulation den QSPI-Speicher (Flash bzw. PSRAM).
 *
 *   req   Ein-Takt-Puls mit addr (und wdata, wenn we = 1)
 *   ack   Ein-Takt-Puls genau LATENCY Takte nach req; bei Lesen liegt rdata
 *         in diesem Takt an
 *
 * LATENCY = 1 entspricht echtem Block-RAM (ein Move pro Takt). Größere Werte
 * simulieren langsamen Speicher, damit das Anhalten des Kerns getestet wird.
 *
 * Es gibt 2^ADDR_BITS Worte zu 16 Bit; höhere Adressbits werden ignoriert.
 * Inhalt beim Start: INIT_FILE ($readmemh-Format, also .hex/.dhex des Assemblers).
 * In der Simulation kann ihn zusätzlich ein Plusarg überschreiben, z. B.
 * PLUSARG = "imem" liest +imem=pfad/programm.hex.
 */

`default_nettype none

module tta_bram #(
    parameter ADDR_BITS = 12,
    parameter LATENCY   = 1,
    parameter INIT_FILE = "",
    parameter PLUSARG   = ""
) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        req,
    input  wire        we,
    input  wire [15:0] addr,
    input  wire [15:0] wdata,
    output wire        ack,
    output wire [15:0] rdata
);

  localparam WORDS = 1 << ADDR_BITS;

  reg [15:0] mem [0:WORDS-1];

  // --- Anfangsinhalt ----------------------------------------------------------
  // Auf dem FPGA ist der Block-RAM ohnehin mit 0 vorbelegt; die Schleife läuft
  // nur in der Simulation (Quartus und Yosys begrenzen konstante Schleifen).
`ifndef SYNTHESIS
  // synthesis translate_off
  integer i;
  reg [8*512-1:0] plus_file;
  reg [8*64-1:0]  plus_fmt;
  // synthesis translate_on
`endif

  initial begin
`ifndef SYNTHESIS
    // synthesis translate_off
    for (i = 0; i < WORDS; i = i + 1) mem[i] = 16'd0;
    // synthesis translate_on
`endif
    if (INIT_FILE != "") $readmemh(INIT_FILE, mem);
`ifndef SYNTHESIS
    // synthesis translate_off
    if (PLUSARG != "") begin
      plus_fmt = {PLUSARG, "=%s"};
      if ($value$plusargs(plus_fmt, plus_file)) $readmemh(plus_file, mem);
    end
    // synthesis translate_on
`endif
  end

  // --- Speicherzugriff -----------------------------------------------------------
  // Genau die Single-Port-Vorlage von Quartus (synchrones Lesen in jedem Takt,
  // Schreiben mit Enable), damit daraus sicher Block-RAM wird. Gelesen wird also
  // auch ohne req; der Kern nutzt rdata nur im Takt von ack.
  wire [ADDR_BITS-1:0] a = addr[ADDR_BITS-1:0];
  reg  [15:0] q;

  always @(posedge clk) begin
    if (req && we) mem[a] <= wdata;
    q <= mem[a];
  end

  // --- Antwort nach LATENCY Takten ----------------------------------------------
  reg [LATENCY-1:0] pipe;
  always @(posedge clk) begin
    if (!rst_n) pipe <= {LATENCY{1'b0}};
    else if (LATENCY == 1) pipe <= req;
    else pipe <= {pipe, req};
  end
  assign ack = pipe[LATENCY-1];

  // Bei LATENCY > 1 das gelesene Wort bis zur Antwort festhalten.
  reg        req_q;
  reg [15:0] hold;
  always @(posedge clk) begin
    req_q <= req;
    if (req_q) hold <= q;
  end
  assign rdata = (LATENCY == 1) ? q : hold;

endmodule
