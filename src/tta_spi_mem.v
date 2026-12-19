/*
 * TTA-Prozessor: SPI-Speichercontroller für das Tiny-Tapeout-QSPI-Pmod
 * SPDX-License-Identifier: Apache-2.0
 *
 * Bedient die Speicherschnittstelle des Kerns (req/ack, wie tta_bram) über einen
 * gemeinsamen SPI-Bus, vorerst mit 1 Bit pro Takt (SPI-Modus 0):
 *
 *   CS0  Flash (W25Q128): Programm, Befehl 0x03 (Read)
 *   CS1  PSRAM (APS6404): Daten,    Befehle 0x03 (Read) und 0x02 (Write)
 *
 * Wortadresse A liegt an Byteadresse 2*A, höheres Byte zuerst (wie die .bin des
 * Assemblers). Der Flash bleibt nach einem Befehlswort ausgewählt: Wird danach das
 * nächste Wort angefordert, werden nur 16 weitere Bits gelesen statt 48. Ein
 * Datenzugriff oder ein Sprung beendet diesen Lesestrom.
 *
 * SCK = Takt / (2 * HALF). Gelesen wird am Ende der Low-Phase, also HALF Takte
 * nach der fallenden SCK-Flanke, bei der der Speicher sein Bit ausgibt. HALF = 2
 * gibt bei 50 MHz 12,5 MHz SCK und 40 ns für Pad- und Speicherverzögerung
 * (bei 25 MHz auf dem Chip: 6,25 MHz SCK und 80 ns).
 *
 * Nach dem Reset wartet der Controller STARTUP Takte, bevor er den ersten Zugriff
 * startet (das PSRAM braucht 150 µs nach dem Einschalten).
 */

`default_nettype none

module tta_spi_mem #(
    parameter HALF    = 2,
    parameter STARTUP = 8192
) (
    input  wire        clk,
    input  wire        rst_n,

    // Befehlsspeicher
    input  wire        imem_req,
    input  wire [15:0] imem_addr,
    output reg         imem_rvalid,
    output wire [15:0] imem_rdata,

    // Datenspeicher
    input  wire        dmem_req,
    input  wire        dmem_we,
    input  wire [15:0] dmem_addr,
    input  wire [15:0] dmem_wdata,
    output reg         dmem_ack,
    output wire [15:0] dmem_rdata,

    // SPI-Bus
    output reg         cs0_n,
    output reg         cs1_n,
    output reg         sck,
    output wire        mosi,
    input  wire        miso
);

  localparam SW = (STARTUP > 1) ? $clog2(STARTUP + 1) : 1;
  localparam DW = (HALF > 1) ? $clog2(HALF) : 1;

  localparam [1:0] S_IDLE = 2'd0, S_XFER = 2'd1;

  reg [1:0]    state;
  reg [SW-1:0] startup;
  reg [1:0]    gap;        // CS bleibt nach einem Zugriff kurz high
  reg [DW-1:0] div;

  // Schieberegister: Befehl, Adresse und Schreibdaten hinaus, Lesedaten herein
  reg [47:0] shreg;
  reg [5:0]  bits_left;
  reg        sample;

  reg        d_pend;       // Datenzugriff wartet (Befehl liegt schon in shreg)
  reg        i_pend;       // Befehlswort wartet
  reg [15:0] i_addr;
  reg        i_seq;        // i_addr folgt direkt auf das zuletzt gelesene Wort
  reg        flash_open;   // CS0 ist low und der Flash liefert fortlaufend
  reg        target_d;     // laufender Zugriff gehört zum Datenspeicher

  assign mosi       = shreg[47];
  assign imem_rdata = shreg[15:0];
  assign dmem_rdata = shreg[15:0];

  wire idle_ready = (state == S_IDLE) && (startup == 0) && (gap == 0);

  always @(posedge clk) begin
    if (!rst_n) begin
      state       <= S_IDLE;
      startup     <= STARTUP[SW-1:0];
      gap         <= 2'd0;
      div         <= {DW{1'b0}};
      shreg       <= 48'd0;
      bits_left   <= 6'd0;
      sample      <= 1'b0;
      d_pend      <= 1'b0;
      i_pend      <= 1'b0;
      i_addr      <= 16'hFFFF;
      i_seq       <= 1'b0;
      flash_open  <= 1'b0;
      target_d    <= 1'b0;
      cs0_n       <= 1'b1;
      cs1_n       <= 1'b1;
      sck         <= 1'b0;
      imem_rvalid <= 1'b0;
      dmem_ack    <= 1'b0;
    end else begin
      imem_rvalid <= 1'b0;
      dmem_ack    <= 1'b0;
      if (startup != 0) startup <= startup - 1'b1;
      if (gap != 0)     gap     <= gap - 2'd1;

      case (state)
        S_IDLE: if (idle_ready) begin
          if (d_pend) begin
            if (flash_open) begin                // Lesestrom des Flash beenden
              cs0_n      <= 1'b1;
              flash_open <= 1'b0;
              gap        <= 2'd3;
            end else begin
              cs1_n     <= 1'b0;
              target_d  <= 1'b1;
              bits_left <= 6'd48;
              div       <= HALF - 1;
              d_pend    <= 1'b0;
              state     <= S_XFER;
            end
          end else if (i_pend) begin
            if (flash_open && i_seq) begin       // nächstes Wort im Strom
              bits_left <= 6'd16;
              target_d  <= 1'b0;
              div       <= HALF - 1;
              i_pend    <= 1'b0;
              state     <= S_XFER;
            end else if (flash_open) begin       // Sprung: neu adressieren
              cs0_n      <= 1'b1;
              flash_open <= 1'b0;
              gap        <= 2'd3;
            end else begin
              cs0_n      <= 1'b0;
              flash_open <= 1'b1;
              shreg      <= {8'h03, 7'd0, i_addr, 1'b0, 16'd0};
              bits_left  <= 6'd48;
              target_d   <= 1'b0;
              div        <= HALF - 1;
              i_pend     <= 1'b0;
              state      <= S_XFER;
            end
          end
        end

        S_XFER: begin
          if (div != 0) begin
            div <= div - 1'b1;
          end else begin
            div <= HALF - 1;
            if (!sck) begin                      // Ende der Low-Phase: abtasten
              sample <= miso;
              sck    <= 1'b1;
            end else begin                       // Ende der High-Phase: schieben
              sck       <= 1'b0;
              shreg     <= {shreg[46:0], sample};
              bits_left <= bits_left - 6'd1;
              if (bits_left == 6'd1) begin
                state <= S_IDLE;
                if (target_d) begin
                  cs1_n    <= 1'b1;
                  gap      <= 2'd3;
                  dmem_ack <= 1'b1;
                end else begin
                  imem_rvalid <= 1'b1;
                end
              end
            end
          end
        end

        default: state <= S_IDLE;
      endcase

      // Neue Anfragen annehmen (der Kern stellt pro Port nur eine gleichzeitig)
      if (dmem_req) begin
        d_pend <= 1'b1;
        shreg  <= {dmem_we ? 8'h02 : 8'h03, 7'd0, dmem_addr, 1'b0, dmem_we ? dmem_wdata : 16'd0};
      end
      if (imem_req) begin
        i_pend <= 1'b1;
        i_addr <= imem_addr;
        i_seq  <= (imem_addr == i_addr + 16'd1);
      end
    end
  end

endmodule
