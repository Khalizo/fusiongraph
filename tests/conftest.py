"""Pytest fixtures — a small synthetic SQLite DB and a real DB fixture.

The synthetic DB lets tests run without depending on the ~70 MB FusionMatDB
file. If the real DB exists on disk we expose it as an optional fixture for
integration checks.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest

from fusiongraph.builder import FusionGraphBuilder

REAL_DB = Path(
    "/Users/khalizo/Documents/coding_projects/fusion_energy/data/fusionmatdb.sqlite"
)


def _make_synthetic_db(path: Path) -> None:
    con = sqlite3.connect(path)
    cur = con.cursor()
    cur.executescript(
        """
        CREATE TABLE papers (
            id TEXT PRIMARY KEY,
            title TEXT,
            year INTEGER,
            source_url TEXT
        );
        CREATE TABLE materials (
            id INTEGER PRIMARY KEY,
            paper_id TEXT,
            name TEXT,
            class TEXT
        );
        CREATE TABLE irradiation_conditions (
            id INTEGER PRIMARY KEY,
            paper_id TEXT,
            material_id INTEGER,
            reactor TEXT,
            particle TEXT,
            irradiation_temp REAL,
            dose_dpa REAL
        );
        CREATE TABLE mechanical_properties (
            id INTEGER PRIMARY KEY,
            paper_id TEXT,
            material_id INTEGER,
            irradiation_id INTEGER,
            yield_strength_mpa_irradiated REAL,
            uts_mpa_irradiated REAL,
            elongation_pct_irradiated REAL,
            fracture_toughness_mpa_sqrt_m REAL,
            dbtt_k_irradiated REAL,
            hardness_value REAL,
            volumetric_swelling_pct REAL,
            void_diameter_nm REAL,
            thermal_conductivity_irradiated REAL,
            electrical_resistivity_uohm_cm_irradiated REAL,
            creep_strain_pct REAL,
            fatigue_cycles_to_failure REAL
        );
        """
    )
    # 2 papers, 3 materials, 4 irradiation conditions, 5 mechanical rows.
    cur.execute(
        "INSERT INTO papers VALUES (?, ?, ?, ?)",
        ("ornl_42", "ORNL vol 42", 2020,
         "https://fmp.ornl.gov/semiannual-progress-reports/fusion-materials-semiannual-progress-report-42.pdf"),
    )
    cur.execute(
        "INSERT INTO papers VALUES (?, ?, ?, ?)",
        ("sdc_ic_iter", "SDC-IC ITER library", 2022,
         "https://github.com/Structural-Mechanics/SDC-IC-Material-Library"),
    )
    cur.executemany(
        "INSERT INTO materials VALUES (?, ?, ?, ?)",
        [
            (1, "ornl_42", "F82H", "RAFM_steel"),
            (2, "ornl_42", "V-4Cr-4Ti", "vanadium_alloy"),
            (3, "sdc_ic_iter", "CuCrZr", "copper_alloy"),
        ],
    )
    cur.executemany(
        "INSERT INTO irradiation_conditions VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (1, "ornl_42", 1, "HFIR", "neutron", 350.0, 5.0),
            (2, "ornl_42", 1, "FFTF/MOTA 2B", "neutron", 500.0, 25.0),
            (3, "ornl_42", 2, "HFIR", "neutron", 400.0, 10.0),
            (4, "sdc_ic_iter", 3, "ion_beam", "ion", 200.0, 0.5),
        ],
    )
    cur.executemany(
        "INSERT INTO mechanical_properties (id, paper_id, material_id, irradiation_id, "
        "yield_strength_mpa_irradiated, uts_mpa_irradiated, volumetric_swelling_pct, hardness_value) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (1, "ornl_42", 1, 1, 650.0, 750.0, None, None),
            (2, "ornl_42", 1, 2, 700.0, 820.0, 0.4, None),
            (3, "ornl_42", 2, 3, 400.0, 510.0, None, 210.0),
            (4, "sdc_ic_iter", 3, 4, 300.0, 410.0, None, None),
            (5, "ornl_42", 1, 1, 620.0, None, None, 200.0),
        ],
    )
    con.commit()
    con.close()


@pytest.fixture(scope="session")
def synthetic_db(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("fusiongraph") / "synthetic.sqlite"
    _make_synthetic_db(path)
    return path


@pytest.fixture(scope="session")
def synthetic_graph(synthetic_db):
    return FusionGraphBuilder.from_sqlite(synthetic_db).build()


@pytest.fixture(scope="session")
def real_db() -> Path:
    if not REAL_DB.exists() or os.environ.get("FUSIONGRAPH_SKIP_REAL"):
        pytest.skip("Real FusionMatDB SQLite not available")
    return REAL_DB
