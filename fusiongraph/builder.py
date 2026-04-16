"""FusionGraphBuilder — construct a NetworkX knowledge graph from FusionMatDB.

Key design decisions:

* **Aggregate, don't duplicate.** FusionMatDB has 22,269 mechanical-property rows
  and 16,654 irradiation rows. Creating one node per measurement would give a
  hairball. Instead we collapse to (Material class x Facility) and
  (Material class x Property) edges with `weight` = record count.
* **Canonicalise.** Reactor names like ``FFTF/MOTA 2B`` map to the canonical
  facility ``FFTF``; ion-beam variants collapse to ``ion_beam``.
* **Condition binning.** Continuous (dose, temperature) get 3x3 bins so
  ``find_white_space()`` can flag sparse material-class-condition combinations.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import networkx as nx
import pandas as pd

from fusiongraph.schema import (
    ConditionNode,
    EdgeType,
    FacilityNode,
    MaterialNode,
    NodeType,
    PropertyNode,
    ReportNode,
)


# ---- Canonical facility mapping --------------------------------------------

_FACILITY_FAMILIES = {
    "HFIR": "fission",
    "ATR": "fission",
    "BOR-60": "fission",
    "BR2": "fission",
    "EBR-II": "fission",
    "JOYO": "fission",
    "FFTF": "fission",       # FFTF-MOTA, FFTF/MOTA 2B all collapse here
    "MOTA": "fission",       # stand-alone MOTA irradiations
    "ORR": "fission",
    "HFBR": "fission",
    "HFR": "fission",
    "DR-3": "fission",
    "BN-350": "fission",
    "BN-600": "fission",
    "JMTR": "fission",
    "TRIGA": "fission",
    "SM": "fission",          # SM-1/2/3 / SMT capsule family
    "LWR": "fission",
    "FBR": "fission",
    "generic_fission": "fission",
    "RTNS-II": "ion",
    "ion_beam": "ion",
    "HVEM": "ion",            # high-voltage electron microscope in-situ
    "LAMPF": "proton",
    "LASREF": "proton",
    "SNS": "proton",
    "fusion_reactor_estimate": "fusion_estimate",
    "other_reactor": "other",
}


# Ordered list of (substring, canonical) — first hit wins. Ordering matters:
# longer / more specific substrings come first so ``FFTF/MOTA`` maps to FFTF.
_FACILITY_PATTERNS: list[tuple[str, str]] = [
    ("high flux isotope reactor", "HFIR"),
    ("fast flux test facility", "FFTF"),
    ("fftf", "FFTF"),
    ("hfir", "HFIR"),
    ("hfbr", "HFBR"),
    ("hfr", "HFR"),
    ("ebr-ii", "EBR-II"),
    ("ebr ii", "EBR-II"),
    ("bor-60", "BOR-60"),
    ("bor60", "BOR-60"),
    ("br-2", "BR2"),
    ("br2", "BR2"),
    ("bn-350", "BN-350"),
    ("bn-600", "BN-600"),
    ("jmtr", "JMTR"),
    ("joyo", "JOYO"),
    ("triga", "TRIGA"),
    ("dr-3", "DR-3"),
    ("lamp", "LAMPF"),
    ("lasref", "LASREF"),
    ("rtns", "RTNS-II"),
    ("sns", "SNS"),
    ("atr", "ATR"),
    ("orr", "ORR"),
    ("mota", "MOTA"),      # standalone MOTA entries (no FFTF prefix)
    ("smt", "SM"),
    ("sm-", "SM"),
    ("hvem", "HVEM"),
    ("ion", "ion_beam"),
    ("proton", "proton"),
    ("fusion_reactor", "fusion_reactor_estimate"),
    ("fusion reactor", "fusion_reactor_estimate"),
    ("lwr", "LWR"),
    ("fbr", "FBR"),
    ("fission", "generic_fission"),
]


def _canonicalise_facility(raw: Optional[str]) -> Optional[str]:
    """Map a messy reactor string to a canonical facility key."""
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    lower = s.lower()
    for substr, canon in _FACILITY_PATTERNS:
        if substr in lower:
            return canon
    return "other_reactor"


def _facility_family(canon: str) -> str:
    return _FACILITY_FAMILIES.get(canon, "other")


# ---- Condition binning ------------------------------------------------------

DOSE_BINS = [
    ("low_dose", 0.0, 1.0),
    ("mid_dose", 1.0, 20.0),
    ("high_dose", 20.0, float("inf")),
]
TEMP_BINS = [
    ("low_T", -float("inf"), 300.0),
    ("mid_T", 300.0, 600.0),
    ("high_T", 600.0, float("inf")),
]


def _bin_dose(dpa: Optional[float]) -> Optional[str]:
    if dpa is None:
        return None
    for name, lo, hi in DOSE_BINS:
        if lo <= dpa < hi:
            return name
    return None


def _bin_temp(temp_c: Optional[float]) -> Optional[str]:
    """Bin irradiation temperature (already in deg C in the DB)."""
    if temp_c is None:
        return None
    for name, lo, hi in TEMP_BINS:
        if lo <= temp_c < hi:
            return name
    return None


# ---- Property registry ------------------------------------------------------

# (db_column, property_key, unit, predicate)
_PROPERTY_COLUMNS = [
    ("yield_strength_mpa_irradiated", "yield_strength", "MPa", None),
    ("uts_mpa_irradiated", "uts", "MPa", None),
    ("elongation_pct_irradiated", "elongation", "%", None),
    ("fracture_toughness_mpa_sqrt_m", "fracture_toughness", "MPa·m^0.5", None),
    ("dbtt_k_irradiated", "dbtt", "K", None),
    ("hardness_value", "hardness", "HV", None),
    ("volumetric_swelling_pct", "swelling", "%", None),
    ("void_diameter_nm", "void_diameter", "nm", None),
    ("thermal_conductivity_irradiated", "thermal_conductivity", "W/m/K", None),
    ("electrical_resistivity_uohm_cm_irradiated", "electrical_resistivity", "uOhm.cm", None),
    ("creep_strain_pct", "creep_strain", "%", None),
    ("fatigue_cycles_to_failure", "fatigue_life", "cycles", None),
]


# ---- Report naming ---------------------------------------------------------

def _report_label(source_url: Optional[str], paper_id) -> tuple[str, str]:
    """Return (canonical_id, source_key) for a papers row."""
    # Prefer the url's report number when available — keeps ORNL volumes canonical.
    if source_url is not None:
        s = str(source_url)
        if "SDC-IC" in s or "sdc-ic" in s.lower():
            return "report:sdc_ic", "sdc_ic"
        m = re.search(r"semiannual-progress-report-(\d+)", s)
        if m:
            vol = int(m.group(1))
            return f"report:ornl_vol_{vol}", f"ornl_vol_{vol}"

    # Fall back to the paper_id string itself (e.g. "ornl_10" -> ornl_vol_10).
    pid = str(paper_id) if paper_id is not None else "unknown"
    m = re.fullmatch(r"ornl_(\d+)", pid)
    if m:
        vol = int(m.group(1))
        return f"report:ornl_vol_{vol}", f"ornl_vol_{vol}"
    if "sdc" in pid.lower():
        return "report:sdc_ic", "sdc_ic"
    return f"report:{pid}", pid


# ---- Builder ---------------------------------------------------------------

@dataclass
class FusionGraphBuilder:
    """Load FusionMatDB tables into memory and assemble a networkx graph."""

    materials: pd.DataFrame
    irradiation: pd.DataFrame
    mechanical: pd.DataFrame
    papers: pd.DataFrame

    # ------- constructors --------

    @classmethod
    def from_sqlite(cls, path: str | Path) -> "FusionGraphBuilder":
        """Load all four tables from a FusionMatDB SQLite file."""
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"SQLite database not found: {p}")
        con = sqlite3.connect(str(p))
        try:
            materials = pd.read_sql_query(
                "SELECT id, paper_id, name, class FROM materials", con
            )
            irradiation = pd.read_sql_query(
                "SELECT id, paper_id, material_id, reactor, particle, "
                "irradiation_temp, dose_dpa FROM irradiation_conditions",
                con,
            )
            mech_cols = ["id", "paper_id", "material_id", "irradiation_id"] + [
                col for col, *_ in _PROPERTY_COLUMNS
            ]
            mechanical = pd.read_sql_query(
                f"SELECT {', '.join(mech_cols)} FROM mechanical_properties", con
            )
            papers = pd.read_sql_query(
                "SELECT id, source_url, year FROM papers", con
            )
        finally:
            con.close()
        return cls(
            materials=materials,
            irradiation=irradiation,
            mechanical=mechanical,
            papers=papers,
        )

    # ------- public build entry point --------

    def build(self) -> nx.MultiDiGraph:
        """Assemble the knowledge graph. Nodes first, then edges in four passes."""
        G: nx.MultiDiGraph = nx.MultiDiGraph()
        self._add_material_nodes(G)
        self._add_property_nodes(G)
        self._add_condition_nodes(G)
        self._add_facility_nodes(G)
        self._add_report_nodes(G)

        self._add_exhibits_edges(G)
        self._add_tested_at_edges(G)
        self._add_measured_under_edges(G)
        self._add_documented_in_edges(G)

        # Prune isolated nodes with no edges — they clutter the layout.
        isolates = [n for n in G.nodes if G.degree(n) == 0]
        G.remove_nodes_from(isolates)
        return G

    # ------- node passes --------

    def _add_material_nodes(self, G: nx.MultiDiGraph) -> None:
        df = self.materials.dropna(subset=["class"]).copy()
        grouped = (
            df.groupby("class")
            .agg(n_records=("id", "count"), n_alloys=("name", "nunique"))
            .reset_index()
        )
        for _, row in grouped.iterrows():
            cls = row["class"]
            node = MaterialNode(
                id=f"material:{cls}",
                label=cls,
                material_class=cls,
                n_records=int(row["n_records"]),
                n_alloys=int(row["n_alloys"]),
            )
            G.add_node(node.id, **node.model_dump(mode="json"))

    def _add_property_nodes(self, G: nx.MultiDiGraph) -> None:
        for col, key, unit, _ in _PROPERTY_COLUMNS:
            if col not in self.mechanical.columns:
                continue
            n = int(self.mechanical[col].notna().sum())
            if n == 0:
                continue
            node = PropertyNode(
                id=f"property:{key}",
                label=key.replace("_", " "),
                property_key=key,
                unit=unit,
                n_records=n,
            )
            G.add_node(node.id, **node.model_dump(mode="json"))

    def _add_condition_nodes(self, G: nx.MultiDiGraph) -> None:
        for dose_name, _, _ in DOSE_BINS:
            for temp_name, _, _ in TEMP_BINS:
                node_id = f"condition:{dose_name}__{temp_name}"
                node = ConditionNode(
                    id=node_id,
                    label=f"{dose_name} / {temp_name}",
                    dose_bin=dose_name,
                    temp_bin=temp_name,
                    n_records=0,
                )
                G.add_node(node.id, **node.model_dump(mode="json"))

    def _add_facility_nodes(self, G: nx.MultiDiGraph) -> None:
        facilities = (
            self.irradiation["reactor"]
            .dropna()
            .map(_canonicalise_facility)
            .dropna()
            .value_counts()
        )
        for canon, n in facilities.items():
            node = FacilityNode(
                id=f"facility:{canon}",
                label=canon,
                family=_facility_family(canon),
                n_records=int(n),
            )
            G.add_node(node.id, **node.model_dump(mode="json"))

    def _add_report_nodes(self, G: nx.MultiDiGraph) -> None:
        paper_records = (
            self.materials.groupby("paper_id")
            .size()
            .rename("n_records")
            .reset_index()
        )
        merged = paper_records.merge(
            self.papers, left_on="paper_id", right_on="id", how="left"
        )
        for _, row in merged.iterrows():
            canon_id, source_key = _report_label(row.get("source_url"), row["paper_id"])
            year = row.get("year")
            year_int = int(year) if pd.notna(year) else None
            node = ReportNode(
                id=canon_id,
                label=source_key,
                source=source_key,
                year=year_int,
                n_records=int(row["n_records"]),
            )
            # A given source_key (e.g. sdc_ic) can collide across paper_ids —
            # accumulate the record counts instead of overwriting.
            if canon_id in G.nodes:
                G.nodes[canon_id]["n_records"] += int(row["n_records"])
            else:
                G.add_node(canon_id, **node.model_dump(mode="json"))

    # ------- edge passes --------

    def _material_id_to_class(self) -> dict[int, str]:
        return dict(
            self.materials.dropna(subset=["class"]).set_index("id")["class"].items()
        )

    def _add_exhibits_edges(self, G: nx.MultiDiGraph) -> None:
        mat_class = self._material_id_to_class()
        mech = self.mechanical.copy()
        mech["material_class"] = mech["material_id"].map(mat_class)
        mech = mech.dropna(subset=["material_class"])

        for col, key, _, _ in _PROPERTY_COLUMNS:
            if col not in mech.columns:
                continue
            sub = mech[mech[col].notna()]
            if sub.empty:
                continue
            counts = sub.groupby("material_class").size()
            for cls, n in counts.items():
                src = f"material:{cls}"
                dst = f"property:{key}"
                if src in G.nodes and dst in G.nodes:
                    G.add_edge(
                        src, dst, key=EdgeType.EXHIBITS.value,
                        relation=EdgeType.EXHIBITS.value, weight=int(n),
                    )

    def _add_tested_at_edges(self, G: nx.MultiDiGraph) -> None:
        mat_class = self._material_id_to_class()
        irr = self.irradiation.copy()
        irr["material_class"] = irr["material_id"].map(mat_class)
        irr["facility"] = irr["reactor"].map(_canonicalise_facility)
        irr = irr.dropna(subset=["material_class", "facility"])
        counts = irr.groupby(["material_class", "facility"]).size()
        for (cls, facility), n in counts.items():
            src = f"material:{cls}"
            dst = f"facility:{facility}"
            if src in G.nodes and dst in G.nodes:
                G.add_edge(
                    src, dst, key=EdgeType.TESTED_AT.value,
                    relation=EdgeType.TESTED_AT.value, weight=int(n),
                )

    def _add_measured_under_edges(self, G: nx.MultiDiGraph) -> None:
        mat_class = self._material_id_to_class()
        irr = self.irradiation.copy()
        irr["material_class"] = irr["material_id"].map(mat_class)
        irr["dose_bin"] = irr["dose_dpa"].map(_bin_dose)
        irr["temp_bin"] = irr["irradiation_temp"].map(_bin_temp)
        irr = irr.dropna(subset=["material_class", "dose_bin", "temp_bin"])
        counts = irr.groupby(["material_class", "dose_bin", "temp_bin"]).size()
        for (cls, dose_bin, temp_bin), n in counts.items():
            src = f"material:{cls}"
            dst = f"condition:{dose_bin}__{temp_bin}"
            if src in G.nodes and dst in G.nodes:
                G.add_edge(
                    src, dst, key=EdgeType.MEASURED_UNDER.value,
                    relation=EdgeType.MEASURED_UNDER.value, weight=int(n),
                )
                # Accumulate record count on the condition node itself.
                G.nodes[dst]["n_records"] = int(G.nodes[dst].get("n_records", 0)) + int(n)

    def _add_documented_in_edges(self, G: nx.MultiDiGraph) -> None:
        mats = self.materials.dropna(subset=["class"]).copy()
        papers = self.papers.set_index("id")
        counts = mats.groupby(["class", "paper_id"]).size()
        for (cls, paper_id), n in counts.items():
            source_url = papers.loc[paper_id, "source_url"] if paper_id in papers.index else None
            canon_id, _ = _report_label(source_url, paper_id)
            src = f"material:{cls}"
            if src in G.nodes and canon_id in G.nodes:
                G.add_edge(
                    src, canon_id, key=EdgeType.DOCUMENTED_IN.value,
                    relation=EdgeType.DOCUMENTED_IN.value, weight=int(n),
                )


__all__ = ["FusionGraphBuilder"]
