"""Relationship graph: refresh, bounded traversal and capture as evidence (FR-402..FR-404, FR-703, FR-708).

A requested depth or node count above the cap is refused with the cap named,
never silently reduced (FR-404 E1).
"""
import hashlib
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import require_role
from app.database import get_db
from app.models.case import Case
from app.models.customer import Customer
from app.models.enums import CaseStatus, EvidenceType, UserRole
from app.models.evidence import Evidence
from app.models.graph import GraphVersion
from app.models.user import User
from app.routers.cases import _first_alert_correlation
from app.schemas.graph import (
    GraphCaptureRequest, GraphEdgeOut, GraphNodeOut, GraphResponse, GraphSignalOut, GraphStatus,
)
from app.schemas.evidence import EvidenceOut
from app.services import graph as svc
from app.services.audit import OBJECT_CASE, OBJECT_GRAPH, record_transition

router = APIRouter()
entity_router = APIRouter()

# FRD §4.2: graph investigation is open to Analyst, Triage, Investigator and up, plus Auditor; not Admin, Data Ops or Management.
VIEW_ROLES = (
    UserRole.ROLE_ANALYST, UserRole.ROLE_TRIAGE, UserRole.ROLE_INVESTIGATOR, UserRole.ROLE_SENIOR_INVESTIGATOR,
    UserRole.ROLE_MLRO, UserRole.ROLE_AUDITOR,
)
REFRESH_ROLES = (UserRole.ROLE_ADMIN, UserRole.ROLE_DATA_OPS, UserRole.ROLE_ANALYST, UserRole.ROLE_MLRO)
CAPTURE_ROLES = (UserRole.ROLE_INVESTIGATOR, UserRole.ROLE_SENIOR_INVESTIGATOR, UserRole.ROLE_MLRO)


def _status(db: Session) -> GraphStatus:
    version = svc.active_version(db)
    base = dict(depth_cap=svc.DEPTH_CAP, node_cap=svc.NODE_CAP, edge_types_built=list(svc.EDGE_TYPES_BUILT), interpretation_caption=svc.CAPTION)
    if version is None:
        return GraphStatus(built=False, **base)
    fresh = svc.freshness(db, version)
    return GraphStatus(
        built=True, graph_version=version.version, graph_refreshed_at=version.refreshed_at, node_count=version.node_count,
        edge_count=version.edge_count, stale=fresh["stale"], transactions_since_refresh=fresh["transactions_since_refresh"], **base,
    )


@router.get("/status", response_model=GraphStatus, dependencies=[Depends(require_role(*VIEW_ROLES, *REFRESH_ROLES))])
def graph_status(db: Session = Depends(get_db)) -> GraphStatus:
    return _status(db)


@router.post("/refresh", response_model=GraphStatus, status_code=status.HTTP_201_CREATED)
def refresh_graph(user: User = Depends(require_role(*REFRESH_ROLES)), db: Session = Depends(get_db)) -> GraphStatus:
    """A failed refresh leaves the previous version active (C-08)."""
    try:
        svc.build_graph(db, user)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Penyegaran graf gagal; graf sebelumnya tetap dipakai dan ditandai usang."
        ) from exc
    return _status(db)


def _validated(depth: int, max_nodes: int) -> None:
    if depth > svc.DEPTH_CAP:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"Kedalaman {depth} melebihi batas {svc.DEPTH_CAP}. Permintaan ditolak, tidak dikurangi diam-diam.")
    if max_nodes > svc.NODE_CAP:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"Batas simpul {max_nodes} melebihi batas {svc.NODE_CAP}. Permintaan ditolak, tidak dikurangi diam-diam.")


def _build_response(db: Session, customer: Customer, depth: int, max_nodes: int) -> tuple[GraphResponse, dict]:
    version = svc.active_version(db)
    if version is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Graf belum dibangun. Segarkan graf terlebih dahulu.")
    seed = svc.customer_key(customer.customer_ref)
    try:
        result = svc.traverse(db, version, seed, depth, max_nodes)
    except svc.GraphUnavailable as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    fresh = svc.freshness(db, version)
    nodes = [
        GraphNodeOut(
            key=n.node_key, node_type=n.node_type, label=n.label, depth=result["depth_of"][n.node_key], customer_id=n.customer_id,
            customer_ref=n.attrs.get("customer_ref"), component_size=n.component_size, attrs=n.attrs,
        )
        for n in result["nodes"]
    ]
    edges = [
        GraphEdgeOut(
            from_key=e.from_key, to_key=e.to_key, edge_type=e.edge_type, first_seen=e.first_seen, last_seen=e.last_seen,
            occurrence_count=e.occurrence_count, weight=e.weight, specificity_flag=e.specificity_flag, attrs=e.attrs,
        )
        for e in result["edges"]
    ]
    response = GraphResponse(
        seed_key=seed, nodes=nodes, edges=edges, truncated=result["truncated"], depth_requested=depth, depth_cap=svc.DEPTH_CAP,
        node_cap=svc.NODE_CAP, signals=[GraphSignalOut(**s) for s in svc.signals(db, version, seed)], edge_types_built=list(svc.EDGE_TYPES_BUILT),
        interpretation_caption=svc.CAPTION, **fresh,
    )
    return response, result


@entity_router.get("/{customer_id}/graph", response_model=GraphResponse)
def entity_graph(
    customer_id: uuid.UUID,
    depth: int = Query(svc.DEPTH_CAP, ge=1),
    max_nodes: int = Query(svc.NODE_CAP, ge=2),
    user: User = Depends(require_role(*VIEW_ROLES)),
    db: Session = Depends(get_db),
) -> GraphResponse:
    _validated(depth, max_nodes)
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")
    response, result = _build_response(db, customer, depth, max_nodes)
    record_transition(
        db, correlation_id=uuid.uuid4(), actor=user, object_type=OBJECT_GRAPH, object_id=customer.id, from_state=None, to_state="VIEWED",
        action="GRAPH_VIEWED", reason=None,
        details={"seed": response.seed_key, "depth": depth, "max_nodes": max_nodes, "graph_version": response.graph_version, "truncated": response.truncated},
    )
    db.commit()
    return response


@router.post("/capture", response_model=EvidenceOut, status_code=status.HTTP_201_CREATED)
def capture_graph(payload: GraphCaptureRequest, user: User = Depends(require_role(*CAPTURE_ROLES)), db: Session = Depends(get_db)) -> EvidenceOut:
    """FR-708: re-runs the view with the stored parameters and records them with a digest of what it contained."""
    _validated(payload.depth, payload.max_nodes)
    case = db.get(Case, payload.case_id)
    if case is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    if case.status is CaseStatus.CLOSED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cannot add evidence to a CLOSED case")
    customer = db.get(Customer, payload.customer_id)
    if customer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")
    response, result = _build_response(db, customer, payload.depth, payload.max_nodes)
    digest = svc.snapshot_hash(result)
    description = (
        f"Tangkapan graf relasi — seed {customer.customer_ref}, kedalaman {payload.depth}, batas simpul {payload.max_nodes}, "
        f"graf versi {response.graph_version} ({response.graph_refreshed_at:%Y-%m-%d %H:%M} UTC), "
        f"{len(response.nodes)} simpul / {len(response.edges)} relasi, dipotong: {'ya' if response.truncated else 'tidak'}"
        f"{', graf usang saat ditangkap' if response.stale else ''}. {svc.CAPTION}"
    )
    correlation_id = _first_alert_correlation(db, case.id)
    evidence = Evidence(
        case_id=case.id, uploaded_by=user.id, correlation_id=correlation_id, evidence_type=EvidenceType.OTHER,
        file_name=f"graph-{customer.customer_ref}-v{response.graph_version}.json", file_hash=digest, file_size_bytes=None,
        storage_uri=f"evidence://{case.id}/{digest}", description=description,
    )
    db.add(evidence)
    db.flush()
    record_transition(
        db, correlation_id=correlation_id, actor=user, object_type=OBJECT_CASE, object_id=case.id, from_state=case.status.value,
        to_state=case.status.value, action="EVIDENCE_UPLOADED", reason=f"Tangkapan graf: {customer.customer_ref}",
        details={"evidence_id": str(evidence.id), "file_hash": digest, "depth": payload.depth, "max_nodes": payload.max_nodes, "graph_version": response.graph_version},
    )
    db.commit()
    from app.routers.evidence import _evidence_out
    return _evidence_out(evidence, user.email)
