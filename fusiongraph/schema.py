"""Graph schema — node/edge type enums and Pydantic node models.

FusionGraph models the FusionMatDB corpus as a heterogeneous knowledge graph
with 5 node types and 4 edge types. Measurement rows are aggregated into
weighted edges between canonical entities instead of creating one node per
row — this keeps the graph small enough to render and reason about, while
preserving the "who was tested where, under what conditions" story that
matters for experiment planning.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class NodeType(str, Enum):
    """The five canonical entity types in a FusionGraph."""

    MATERIAL = "material"          # 19 material classes (rafm_steel, tungsten, ...)
    PROPERTY = "property"          # yield_strength, uts, swelling, hardness, dbtt, ...
    CONDITION = "condition"        # binned (dose x temp): "low_dose_low_T", etc.
    FACILITY = "facility"          # HFIR, ATR, BOR-60, BR2, EBR-II, JOYO, ion_beam, ...
    REPORT = "report"              # ORNL volume number or SDC-IC


class EdgeType(str, Enum):
    """Relations between entities. Edges carry a `weight` attribute = record count."""

    TESTED_AT = "tested_at"            # Material -> Facility
    EXHIBITS = "exhibits"              # Material -> Property
    MEASURED_UNDER = "measured_under"  # Material -> Condition
    DOCUMENTED_IN = "documented_in"    # Material -> Report


# ---- Node payload models ---------------------------------------------------

class _BaseNode(BaseModel):
    """Common fields for all graph nodes."""

    id: str = Field(..., description="Stable canonical node id, e.g. 'material:rafm_steel'.")
    label: str = Field(..., description="Human-readable label for display.")
    node_type: NodeType


class MaterialNode(_BaseNode):
    node_type: NodeType = NodeType.MATERIAL
    material_class: str
    n_records: int = 0
    n_alloys: int = 0


class PropertyNode(_BaseNode):
    node_type: NodeType = NodeType.PROPERTY
    property_key: str
    unit: Optional[str] = None
    n_records: int = 0


class ConditionNode(_BaseNode):
    node_type: NodeType = NodeType.CONDITION
    dose_bin: str  # low_dose | mid_dose | high_dose
    temp_bin: str  # low_T | mid_T | high_T
    n_records: int = 0


class FacilityNode(_BaseNode):
    node_type: NodeType = NodeType.FACILITY
    family: str  # fission | ion | proton | fusion_estimate | other
    n_records: int = 0


class ReportNode(_BaseNode):
    node_type: NodeType = NodeType.REPORT
    source: str  # "ornl_vol_N" | "sdc_ic"
    year: Optional[int] = None
    n_records: int = 0


NODE_COLOR = {
    NodeType.MATERIAL: "#E74C3C",   # red
    NodeType.PROPERTY: "#3498DB",   # blue
    NodeType.CONDITION: "#F1C40F",  # yellow
    NodeType.FACILITY: "#2ECC71",   # green
    NodeType.REPORT: "#9B59B6",     # purple
}
