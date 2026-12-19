`default_nettype none
`timescale 1ns / 1ps

/* Verhaltensmodell eines SPI-Speichers (W25Q128-Flash bzw. APS6404-PSRAM) für die
   Simulation, SPI-Modus 0: 0x03 Read (fortlaufend, beliebig lang), 0x02 Write.
   Der Inhalt liegt als 16-Bit-Worte in mem; Byteadresse 2*A ist das höhere Byte von
   mem[A]. TV ist die Ausgabeverzögerung nach der fallenden SCK-Flanke. */
module spi_mem_model #(
    parameter TV = 8
) (
    input  wire cs_n,
    input  wire sck,
    input  wire mosi,
    output reg  miso
);

  reg [15:0] mem [0:65535];
  reg [7:0]  cmd;
  reg [23:0] addr;
  reg [7:0]  wbyte;
  integer    cnt, rbit, i;
  integer    errors = 0;

  initial begin
    miso = 1'b0;
    cnt  = 0;
    rbit = 0;
    for (i = 0; i < 65536; i = i + 1) mem[i] = 16'd0;
  end

  function [7:0] get_byte(input [23:0] a);
    get_byte = a[0] ? mem[a[16:1]][7:0] : mem[a[16:1]][15:8];
  endfunction

  always @(negedge cs_n) begin
    cnt  = 0;
    rbit = 0;
  end

  always @(posedge sck) if (!cs_n) begin
    if (cnt < 8)
      cmd = {cmd[6:0], mosi};
    else if (cnt < 32)
      addr = {addr[22:0], mosi};
    else if (cmd == 8'h02) begin
      wbyte = {wbyte[6:0], mosi};
      if ((cnt - 32) % 8 == 7) begin : wr
        reg [23:0] a;
        a = addr + (cnt - 32) / 8;
        if (a[0]) mem[a[16:1]][7:0]  = wbyte;
        else      mem[a[16:1]][15:8] = wbyte;
      end
    end
    if (cnt == 8 && cmd != 8'h03 && cmd != 8'h02) begin
      $display("%m: unbekannter SPI-Befehl %02x", cmd);
      errors = errors + 1;
    end
    cnt = cnt + 1;
  end

  always @(negedge sck) if (!cs_n && cnt >= 32 && cmd == 8'h03) begin : rd
    reg [7:0] b;
    b = get_byte(addr + rbit / 8);
    miso <= #TV b[7 - rbit % 8];
    rbit = rbit + 1;
  end

endmodule
