/*
 * TTA-Prozessor: UART, 8N1
 * SPDX-License-Identifier: Apache-2.0
 *
 * Ein Bit dauert DIV + 1 Takte (Baudrate = Takt / (UART.DIV + 1)).
 *
 * Senden: ein Byte Puffer. Nach dem Schreiben auf UART.TX ist tx_busy genau
 * 10 * (DIV + 1) Takte lang gesetzt. Ein Schreiben während tx_busy wird verworfen.
 *
 * Empfangen: Startbit erkennen, in der Bitmitte abtasten, Byte in eine Queue mit
 * 8 Einträgen schreiben. Ist die Queue voll, gehen weitere Bytes verloren.
 * rx_data ist das älteste Byte, rx_pop entfernt es.
 */

`default_nettype none

module tta_uart (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        div_we,
    input  wire        tx_we,
    input  wire [15:0] value,
    input  wire        rx_pop,
    output wire        tx_busy,
    output wire        rx_avail,
    output wire        rx_full,
    output wire [7:0]  rx_data,
    input  wire        rx,
    output wire        tx
);

  reg [15:0] div;
  always @(posedge clk) begin
    if (!rst_n)      div <= 16'd0;
    else if (div_we) div <= value;
  end

  // --- Senden -----------------------------------------------------------------
  reg [9:0]  tx_shift;   // {Stopbit, Daten[7:0], Startbit}, LSB zuerst
  reg [3:0]  tx_bits;    // verbleibende Bits, 0 = frei
  reg [15:0] tx_cnt;

  assign tx_busy = (tx_bits != 4'd0);
  assign tx      = tx_busy ? tx_shift[0] : 1'b1;

  always @(posedge clk) begin
    if (!rst_n) begin
      tx_shift <= 10'h3FF;
      tx_bits  <= 4'd0;
      tx_cnt   <= 16'd0;
    end else if (!tx_busy) begin
      if (tx_we) begin
        tx_shift <= {1'b1, value[7:0], 1'b0};
        tx_bits  <= 4'd10;
        tx_cnt   <= div;
      end
    end else if (tx_cnt == 16'd0) begin
      tx_shift <= {1'b1, tx_shift[9:1]};
      tx_bits  <= tx_bits - 4'd1;
      tx_cnt   <= div;
    end else begin
      tx_cnt <= tx_cnt - 16'd1;
    end
  end

  // --- Empfangen --------------------------------------------------------------
  reg        rx_s1, rx_s2;   // Synchronisierer
  reg [3:0]  rx_bits;        // 0 = warten, 10 = Startbit, 9..2 = Daten, 1 = Stopbit
  reg [15:0] rx_cnt;
  reg [7:0]  rx_shift;
  reg        rx_done;        // ein vollständiges Byte liegt in rx_shift

  always @(posedge clk) begin
    if (!rst_n) begin
      rx_s1    <= 1'b1;
      rx_s2    <= 1'b1;
      rx_bits  <= 4'd0;
      rx_cnt   <= 16'd0;
      rx_shift <= 8'd0;
      rx_done  <= 1'b0;
    end else begin
      rx_s1   <= rx;
      rx_s2   <= rx_s1;
      rx_done <= 1'b0;
      if (rx_bits == 4'd0) begin
        if (!rx_s2) begin               // fallende Flanke: Startbit
          rx_bits <= 4'd10;
          rx_cnt  <= {1'b0, div[15:1]}; // bis zur Bitmitte
        end
      end else if (rx_cnt != 16'd0) begin
        rx_cnt <= rx_cnt - 16'd1;
      end else begin
        rx_cnt <= div;
        case (rx_bits)
          4'd10:   rx_bits <= rx_s2 ? 4'd0 : 4'd9;   // Störung statt Startbit
          4'd1: begin
            rx_bits <= 4'd0;
            rx_done <= rx_s2;                        // nur mit gültigem Stopbit
          end
          default: begin
            rx_shift <= {rx_s2, rx_shift[7:1]};
            rx_bits  <= rx_bits - 4'd1;
          end
        endcase
      end
    end
  end

  // --- Empfangs-Queue, 8 x 8 Bit ------------------------------------------------
  reg [7:0] fifo [0:7];
  reg [2:0] wr_ptr, rd_ptr;
  reg [3:0] count;

  assign rx_avail = (count != 4'd0);
  assign rx_full  = count[3];
  assign rx_data  = fifo[rd_ptr];

  wire push = rx_done & ~rx_full;
  wire pop  = rx_pop & rx_avail;

  always @(posedge clk) begin
    if (!rst_n) begin
      wr_ptr <= 3'd0;
      rd_ptr <= 3'd0;
      count  <= 4'd0;
    end else begin
      if (push) begin
        fifo[wr_ptr] <= rx_shift;
        wr_ptr       <= wr_ptr + 3'd1;
      end
      if (pop) rd_ptr <= rd_ptr + 3'd1;
      if (push & ~pop)      count <= count + 4'd1;
      else if (pop & ~push) count <= count - 4'd1;
    end
  end

endmodule
