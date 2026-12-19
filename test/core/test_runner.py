# SPDX-License-Identifier: Apache-2.0
"""Baut die Kern-Testbench für mehrere Speicherlatenzen und startet test_core.py.

    cd test/core && pytest -v test_runner.py          (aus der .venv)
"""
import os
from pathlib import Path

import pytest
from cocotb_tools.runner import get_runner

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCES = sorted((ROOT / "src").glob("tta_*.v")) + [
    ROOT / "fpga" / "tta_bram.v", ROOT / "fpga" / "tta_soc.v", HERE / "tb_soc.v"]

# (Befehlsspeicher, Datenspeicher): 1/1 = Block-RAM, sonst langsamer Speicher
DUMP = bool(os.environ.get("TTA_DUMP"))

LATENCIES = [(1, 1), (3, 1), (1, 4), (5, 7)]


@pytest.mark.parametrize("ilat,dlat", LATENCIES, ids=[f"lat{i}-{d}" for i, d in LATENCIES])
def test_core(ilat, dlat):
    runner = get_runner("icarus")
    build_dir = HERE / "sim_build" / f"lat{ilat}_{dlat}"
    runner.build(
        sources=SOURCES,
        hdl_toplevel="tb_soc",
        parameters={"IMEM_LAT": ilat, "DMEM_LAT": dlat},
        build_dir=build_dir,
        always=True,
        waves=DUMP,
    )
    runner.test(
        hdl_toplevel="tb_soc",
        test_module="test_core",
        test_dir=HERE,
        build_dir=build_dir,
        extra_env={"TTA_LAT": f"{ilat},{dlat}", "TTA_SEED": os.environ.get("TTA_SEED", "1")},
        results_xml=str(build_dir / "results.xml"),
        plusargs=["+dump"] if DUMP else [],
        waves=DUMP,
    )


def test_tt_top():
    """Tiny-Tapeout-Top: Kern + SPI-Controller gegen Flash- und PSRAM-Modell."""
    runner = get_runner("icarus")
    build_dir = HERE / "sim_build" / "tt"
    sources = sorted((ROOT / "src").glob("*.v")) + [HERE / "spi_mem_model.v", HERE / "tb_tt.v"]
    runner.build(sources=sources, hdl_toplevel="tb_tt", build_dir=build_dir, always=True, waves=DUMP)
    runner.test(
        hdl_toplevel="tb_tt",
        test_module="test_core",
        test_dir=HERE,
        build_dir=build_dir,
        extra_env={"TTA_TOP": "tt", "TTA_SEED": os.environ.get("TTA_SEED", "1"),
                   "TTA_RANDOM_N": os.environ.get("TTA_RANDOM_N", "10")},
        results_xml=str(build_dir / "results.xml"),
        plusargs=["+dump"] if DUMP else [],
        waves=DUMP,
    )
