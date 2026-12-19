# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0
#
# Vorläufiger Rauchtest für das Top-Modul. Die eigentlichen Kern-Tests gegen den
# Python-Emulator kommen mit dem Block-RAM-Modell dazu.

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles


@cocotb.test()
async def test_reset_pins(dut):
    clock = Clock(dut.clk, 20, unit="ns")  # 50 MHz
    cocotb.start_soon(clock.start())

    dut.ena.value = 1
    dut.ui_in.value = 0b0000_1000  # UART RX ruht auf 1
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 20)

    # alles außer MISO ist Ausgang, nach Reset alle Chip-Selects inaktiv
    assert dut.uio_oe.value == 0b1111_1011
    assert int(dut.uio_out.value) & 0b1100_0001 == 0b1100_0001
    # UART TX ruht auf 1, OUT ist nach Reset 0
    assert int(dut.uo_out.value) == 0b0001_0000
