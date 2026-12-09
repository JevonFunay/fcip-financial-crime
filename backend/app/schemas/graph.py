import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class GraphNodeOut(BaseModel):
    key: str
    node_type: str
    label: str
    depth: int
    customer_id: uuid.UUID | None
    customer_ref: str | None
    component_size: int
    attrs: dict[str, Any]


class GraphEdgeOut(BaseModel):
    from_key: str
    to_key: str
    edge_type: str
    first_seen: datetime | None
    last_seen: datetime | None
    occurrence_count: int
    weight: Decimal
    specificity_flag: str
    attrs: dict[str, Any]


class GraphSignalOut(BaseModel):
    signal_code: str
    value: int | str
    description: str
    parameters: dict[str, Any]


class GraphResponse(BaseModel):
    seed_key: str
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]
    truncated: bool
    depth_requested: int
    depth_cap: int
    node_cap: int
    signals: list[GraphSignalOut]
    graph_version: int
    graph_refreshed_at: datetime
    stale: bool
    transactions_since_refresh: int
    edge_types_built: list[str]
    # Part of the payload, so it survives export and evidence capture (FR-406).
    interpretation_caption: str


class GraphStatus(BaseModel):
    built: bool
    graph_version: int | None = None
    graph_refreshed_at: datetime | None = None
    node_count: int | None = None
    edge_count: int | None = None
    stale: bool = True
    transactions_since_refresh: int = 0
    depth_cap: int
    node_cap: int
    edge_types_built: list[str]
    interpretation_caption: str


class GraphCaptureRequest(BaseModel):
    case_id: uuid.UUID
    customer_id: uuid.UUID
    depth: int = Field(default=3, ge=1)
    max_nodes: int = Field(default=300, ge=2)
