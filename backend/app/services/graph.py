"""Relationship graph: build, traverse, signals (FR-402..FR-404, FR-703).

An edge is an observation, never a conclusion. Every payload carries the caption
below so it survives export and evidence capture (FR-406).
"""
import hashlib
import json
import math
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import case, func, or_, select, update
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.customer import Customer
from app.models.enums import TransactionDirection
from app.models.graph import GraphEdge, GraphNode, GraphVersion
from app.models.transaction import Transaction
from app.models.user import User
from app.services.audit import OBJECT_GRAPH, record_transition

CAPTION = "Relationships are investigation leads, not proof of wrongdoing."
DEPTH_CAP = 3
NODE_CAP = 300
COMPONENT_REPORT_CAP = 500
STALE_AFTER = timedelta(hours=24)
# A device or counterparty seen across this many customers is a shared context (kiosk, biller), not a link.
LOW_SPECIFICITY_DEVICE_CUSTOMERS = 20
LOW_SPECIFICITY_COUNTERPARTY_CUSTOMERS = 30
LOW_SPECIFICITY_FACTOR = 0.3
WEIGHT_COUNT_CAP = 30
PARAMETERS = {
    "low_specificity_device_customers": LOW_SPECIFICITY_DEVICE_CUSTOMERS,
    "low_specificity_counterparty_customers": LOW_SPECIFICITY_COUNTERPARTY_CUSTOMERS,
    "low_specificity_weight_factor": LOW_SPECIFICITY_FACTOR,
    "weight_count_cap": WEIGHT_COUNT_CAP,
}
# FR-402 lists seven edge types; contact and ownership data are not in this data model, so three are built.
EDGE_TYPES_BUILT = ("OWNS_ACCOUNT", "USED_DEVICE", "TRANSACTED_WITH")


class GraphUnavailable(Exception):
    """No active graph, or the seed is not in it."""


def active_version(db: Session) -> GraphVersion | None:
    return db.scalar(select(GraphVersion).where(GraphVersion.is_active.is_(True)))


def customer_key(ref: str) -> str:
    return f"CUSTOMER:{ref}"


def _weight(count: int, last_seen: datetime | None, latest: datetime | None, low: bool) -> float:
    base = min(1.0, math.log1p(count) / math.log1p(WEIGHT_COUNT_CAP))
    recency = 1.0
    if last_seen and latest:
        age = (latest - last_seen).days
        recency = 1.0 if age <= 30 else 0.8 if age <= 90 else 0.6
    return round(base * recency * (LOW_SPECIFICITY_FACTOR if low else 1.0), 3)


class _Components:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def build_graph(db: Session, user: User) -> GraphVersion:
    """Builds a complete new version and flips the active pointer in the same transaction."""
    latest = db.scalar(select(func.max(Transaction.transaction_date)))
    nodes: dict[str, dict] = {}
    edges: dict[tuple[str, str, str], dict] = {}

    def add_node(key: str, node_type: str, label: str, customer_id=None, attrs=None) -> None:
        nodes.setdefault(key, {"node_type": node_type, "label": label, "customer_id": customer_id, "attrs": attrs or {}})

    for c in db.execute(select(Customer.id, Customer.customer_ref, Customer.full_name)):
        add_node(customer_key(c.customer_ref), "CUSTOMER", c.full_name, c.id, {"customer_ref": c.customer_ref})
    account_owner: dict[str, str] = {}
    for a in db.execute(select(Account.account_number, Customer.customer_ref).join(Customer, Account.customer_id == Customer.id)):
        account_owner[a.account_number] = a.customer_ref
        add_node(f"ACCOUNT:{a.account_number}", "ACCOUNT", a.account_number)
        edges[(customer_key(a.customer_ref), f"ACCOUNT:{a.account_number}", "OWNS_ACCOUNT")] = {
            "count": 1, "first": None, "last": None, "attrs": {}, "weight": 1.0, "low": False,
        }

    # USED_DEVICE: customer -> device, from transactions that name a device.
    device_customers: dict[str, set[str]] = defaultdict(set)
    device_rows = db.execute(
        select(Customer.customer_ref, Transaction.device_ref, func.min(Transaction.transaction_date), func.max(Transaction.transaction_date), func.count())
        .join(Account, Transaction.account_id == Account.id).join(Customer, Account.customer_id == Customer.id)
        .where(Transaction.device_ref.is_not(None)).group_by(Customer.customer_ref, Transaction.device_ref)
    ).all()
    for ref, device, first, last, count in device_rows:
        device_customers[device].add(ref)
    for ref, device, first, last, count in device_rows:
        low = len(device_customers[device]) >= LOW_SPECIFICITY_DEVICE_CUSTOMERS
        add_node(f"DEVICE:{device}", "DEVICE", device, attrs={"customers": len(device_customers[device])})
        edges[(customer_key(ref), f"DEVICE:{device}", "USED_DEVICE")] = {
            "count": count, "first": first, "last": last, "attrs": {}, "weight": _weight(count, last, latest, low), "low": low,
        }

    # TRANSACTED_WITH: oriented by the direction money moved. A counterparty that is another customer's account links the customers.
    target = Account.__table__.alias("target_account")
    target_customer = Customer.__table__.alias("target_customer")
    flow_rows = db.execute(
        select(
            Customer.customer_ref, Transaction.counterparty_ref, target_customer.c.customer_ref, Transaction.direction, Transaction.currency,
            func.min(Transaction.transaction_date), func.max(Transaction.transaction_date), func.count(), func.sum(Transaction.amount),
        )
        .join(Account, Transaction.account_id == Account.id).join(Customer, Account.customer_id == Customer.id)
        .outerjoin(target, target.c.account_number == Transaction.counterparty_ref)
        .outerjoin(target_customer, target_customer.c.id == target.c.customer_id)
        .where(Transaction.counterparty_ref.is_not(None))
        .group_by(Customer.customer_ref, Transaction.counterparty_ref, target_customer.c.customer_ref, Transaction.direction, Transaction.currency)
    ).all()
    counterparty_customers: dict[str, set[str]] = defaultdict(set)
    for ref, cp, cp_customer, *_ in flow_rows:
        if cp_customer is None:
            counterparty_customers[cp].add(ref)
    for ref, cp, cp_customer, direction, currency, first, last, count, amount in flow_rows:
        if cp_customer == ref:
            continue
        if cp_customer is not None:
            other, low = customer_key(cp_customer), False
        else:
            other = f"COUNTERPARTY:{cp}"
            low = len(counterparty_customers[cp]) >= LOW_SPECIFICITY_COUNTERPARTY_CUSTOMERS
            add_node(other, "COUNTERPARTY", cp, attrs={"customers": len(counterparty_customers[cp])})
        mine = customer_key(ref)
        pair = (mine, other) if direction is TransactionDirection.DEBIT else (other, mine)
        edge = edges.setdefault((pair[0], pair[1], "TRANSACTED_WITH"), {"count": 0, "first": first, "last": last, "attrs": {"totals": {}}, "low": low})
        edge["count"] += count
        edge["first"] = min(edge["first"], first)
        edge["last"] = max(edge["last"], last)
        edge["low"] = edge["low"] and low
        edge["attrs"]["totals"][currency] = str(Decimal(edge["attrs"]["totals"].get(currency, "0")) + amount)
    for edge in edges.values():
        edge.setdefault("weight", _weight(edge["count"], edge["last"], latest, edge["low"]))

    components = _Components()
    for key in nodes:
        components.find(key)
    for (a, b, _t) in edges:
        components.union(a, b)
    sizes: dict[str, int] = defaultdict(int)
    for key in nodes:
        sizes[components.find(key)] += 1
    ids = {root: i for i, root in enumerate(sorted(sizes), start=1)}

    number = (db.scalar(select(func.max(GraphVersion.version))) or 0) + 1
    version = GraphVersion(version=number, is_active=False, node_count=len(nodes), edge_count=len(edges), parameters=PARAMETERS, built_by=user.id)
    db.add(version)
    db.flush()
    node_rows = [
        {"graph_version_id": version.id, "node_key": key, "node_type": n["node_type"], "label": n["label"], "customer_id": n["customer_id"],
         "component_id": ids[components.find(key)], "component_size": sizes[components.find(key)], "attrs": n["attrs"]}
        for key, n in sorted(nodes.items())
    ]
    edge_rows = [
        {"graph_version_id": version.id, "from_key": a, "to_key": b, "edge_type": t, "first_seen": e["first"], "last_seen": e["last"],
         "occurrence_count": e["count"], "weight": e["weight"], "specificity_flag": "LOW_SPECIFICITY" if e["low"] else "SPECIFIC", "attrs": e["attrs"]}
        for (a, b, t), e in sorted(edges.items())
    ]
    for start in range(0, len(node_rows), 5000):
        db.execute(GraphNode.__table__.insert(), node_rows[start:start + 5000])
    for start in range(0, len(edge_rows), 5000):
        db.execute(GraphEdge.__table__.insert(), edge_rows[start:start + 5000])

    # The swap: previous version stays in the table, only the pointer moves.
    db.execute(update(GraphVersion).where(GraphVersion.is_active.is_(True)).values(is_active=False))
    version.is_active = True
    db.flush()
    record_transition(
        db, correlation_id=uuid.uuid4(), actor=user, object_type=OBJECT_GRAPH, object_id=version.id, from_state=None, to_state="ACTIVE",
        action="GRAPH_REFRESHED", reason=f"Graf versi {number}: {len(nodes)} simpul, {len(edges)} relasi",
        details={"version": number, "nodes": len(nodes), "edges": len(edges), "parameters": PARAMETERS},
    )
    return version


def freshness(db: Session, version: GraphVersion) -> dict:
    now = datetime.now(timezone.utc)
    newer = db.scalar(select(func.count()).select_from(Transaction).where(Transaction.created_at > version.refreshed_at)) or 0
    return {
        "graph_version": version.version, "graph_refreshed_at": version.refreshed_at,
        "stale": now - version.refreshed_at > STALE_AFTER or newer > 0, "transactions_since_refresh": newer,
    }


def _layer(db: Session, vid, frontier: list[str], visited: set[str], limit: int) -> list[str]:
    other = case((GraphEdge.from_key.in_(frontier), GraphEdge.to_key), else_=GraphEdge.from_key)
    rows = db.execute(
        select(other.label("k"), func.max(GraphEdge.weight).label("w"))
        .where(GraphEdge.graph_version_id == vid, or_(GraphEdge.from_key.in_(frontier), GraphEdge.to_key.in_(frontier)), other.not_in(visited))
        .group_by(other).order_by(func.max(GraphEdge.weight).desc(), other).limit(limit)
    ).all()
    return [r.k for r in rows]


def traverse(db: Session, version: GraphVersion, seed_key: str, depth: int, max_nodes: int) -> dict:
    """Layer by layer from the seed. Ties break on (weight desc, key asc), so the same query always returns the same subgraph."""
    if db.scalar(select(GraphNode.id).where(GraphNode.graph_version_id == version.id, GraphNode.node_key == seed_key)) is None:
        raise GraphUnavailable("Pelanggan ini belum ada pada graf versi aktif. Segarkan graf terlebih dahulu.")
    depth_of = {seed_key: 0}
    frontier = [seed_key]
    truncated = False
    for level in range(1, depth + 1):
        room = max_nodes - len(depth_of)
        if room <= 0:
            truncated = truncated or bool(_layer(db, version.id, frontier, set(depth_of), 1))
            break
        found = _layer(db, version.id, frontier, set(depth_of), room + 1)
        if len(found) > room:
            truncated = True
            found = found[:room]
        for key in found:
            depth_of[key] = level
        frontier = found
        if not frontier:
            break
    # Anything still reachable beyond the last layer is simply outside the depth, not truncated.
    keys = sorted(depth_of)
    node_rows = db.scalars(select(GraphNode).where(GraphNode.graph_version_id == version.id, GraphNode.node_key.in_(keys))).all()
    edge_rows = db.scalars(
        select(GraphEdge).where(GraphEdge.graph_version_id == version.id, GraphEdge.from_key.in_(keys), GraphEdge.to_key.in_(keys))
        .order_by(GraphEdge.from_key, GraphEdge.to_key, GraphEdge.edge_type)
    ).all()
    return {"depth_of": depth_of, "nodes": sorted(node_rows, key=lambda n: (depth_of[n.node_key], n.node_key)), "edges": edge_rows, "truncated": truncated}


def signals(db: Session, version: GraphVersion, seed_key: str) -> list[dict]:
    """Descriptive counts with the parameters they were computed with. No verdicts."""
    out: list[dict] = []
    devices = list(db.scalars(select(GraphEdge.to_key).where(GraphEdge.graph_version_id == version.id, GraphEdge.from_key == seed_key, GraphEdge.edge_type == "USED_DEVICE")))
    per_device = {}
    if devices:
        per_device = dict(db.execute(
            select(GraphEdge.to_key, func.count()).where(GraphEdge.graph_version_id == version.id, GraphEdge.edge_type == "USED_DEVICE", GraphEdge.to_key.in_(devices)).group_by(GraphEdge.to_key)
        ).all())
    most = max(per_device.values(), default=0)
    out.append({
        "signal_code": "SHARED_DEVICE_ENTITY_COUNT", "value": most,
        "description": f"{most} pelanggan memakai perangkat yang sama dengan pelanggan ini" if most > 1 else "Tidak ada perangkat yang dipakai bersama pelanggan lain",
        "parameters": {"devices": {k.split(":", 1)[1]: v for k, v in sorted(per_device.items())}, "scope": "seluruh data yang dimuat"},
    })
    node = db.scalar(select(GraphNode).where(GraphNode.graph_version_id == version.id, GraphNode.node_key == seed_key))
    size = node.component_size
    out.append({
        "signal_code": "COMPONENT_SIZE", "value": f"> {COMPONENT_REPORT_CAP}" if size > COMPONENT_REPORT_CAP else size,
        "description": "Jumlah simpul dalam kelompok yang saling terhubung. Kelompok besar sering kali tidak berbahaya, misalnya infrastruktur bersama.",
        "parameters": {"report_cap": COMPONENT_REPORT_CAP},
    })
    for code, column, label in (("FUNNEL_IN_DEGREE", GraphEdge.to_key, "pihak mengirim dana ke pelanggan ini"), ("FUNNEL_OUT_DEGREE", GraphEdge.from_key, "pihak menerima dana dari pelanggan ini")):
        degree = db.scalar(select(func.count()).select_from(GraphEdge).where(GraphEdge.graph_version_id == version.id, GraphEdge.edge_type == "TRANSACTED_WITH", column == seed_key)) or 0
        out.append({"signal_code": code, "value": degree, "description": f"{degree} {label}", "parameters": {"window": "seluruh data yang dimuat"}})
    return out


def snapshot_hash(result: dict) -> str:
    """Canonical digest of what a view contained: the same query on unchanged data gives the same hash (FR-708)."""
    payload = {"nodes": [n.node_key for n in result["nodes"]], "edges": [[e.from_key, e.to_key, e.edge_type] for e in result["edges"]], "truncated": result["truncated"]}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
