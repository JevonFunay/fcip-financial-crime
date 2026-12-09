import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { captureGraph, fetchEntityGraph, fetchGraphStatus, refreshGraph } from "../api/graph";
import { errorMessage } from "../api/errors";
import { useAuth } from "../context/AuthContext";
import { formatDateTime } from "../format";
import type { UserRole } from "../types";
import type { GraphData, GraphEdge, GraphNode } from "../types/investigate";
import { Icon } from "./Icon";
import "../investigate.css";

const VIEW_ROLES: UserRole[] = ["ROLE_ANALYST", "ROLE_TRIAGE", "ROLE_INVESTIGATOR", "ROLE_SENIOR_INVESTIGATOR", "ROLE_MLRO", "ROLE_AUDITOR"];
const REFRESH_ROLES: UserRole[] = ["ROLE_ADMIN", "ROLE_DATA_OPS", "ROLE_ANALYST", "ROLE_MLRO"];
const CAPTURE_ROLES: UserRole[] = ["ROLE_INVESTIGATOR", "ROLE_SENIOR_INVESTIGATOR", "ROLE_MLRO"];

const NODE_LABEL: Record<GraphNode["node_type"], string> = { CUSTOMER: "Pelanggan", ACCOUNT: "Rekening", DEVICE: "Perangkat", COUNTERPARTY: "Pihak lawan" };
const EDGE_LABEL: Record<GraphEdge["edge_type"], string> = { OWNS_ACCOUNT: "Memiliki rekening", USED_DEVICE: "Memakai perangkat", TRANSACTED_WITH: "Bertransaksi dengan" };
const SIGNAL_LABEL: Record<string, string> = {
  SHARED_DEVICE_ENTITY_COUNT: "Pelanggan pada perangkat yang sama", COMPONENT_SIZE: "Ukuran kelompok terhubung",
  FUNNEL_IN_DEGREE: "Pihak yang mengirim dana", FUNNEL_OUT_DEGREE: "Pihak yang menerima dana",
};
const WIDTH = 760;
const HEIGHT = 520;

interface Placed { node: GraphNode; x: number; y: number }

// Rings by distance from the starting customer; order within a ring follows the node key, so the picture is the same every time.
function layout(data: GraphData): Placed[] {
  const byDepth = new Map<number, GraphNode[]>();
  for (const node of data.nodes) byDepth.set(node.depth, [...(byDepth.get(node.depth) ?? []), node]);
  const placed: Placed[] = [];
  const maxDepth = Math.max(...byDepth.keys(), 1);
  const ring = Math.min(WIDTH, HEIGHT) / 2 - 36;
  for (const [depth, nodes] of byDepth) {
    nodes.sort((a, b) => a.key.localeCompare(b.key));
    if (depth === 0) { placed.push({ node: nodes[0], x: WIDTH / 2, y: HEIGHT / 2 }); continue; }
    const radius = (ring * depth) / maxDepth;
    nodes.forEach((node, index) => {
      const angle = (2 * Math.PI * index) / nodes.length - Math.PI / 2 + depth * 0.35;
      placed.push({ node, x: WIDTH / 2 + radius * (WIDTH / HEIGHT) * 0.92 * Math.cos(angle), y: HEIGHT / 2 + radius * Math.sin(angle) });
    });
  }
  return placed;
}

function Shape({ type, x, y, selected }: { type: GraphNode["node_type"]; x: number; y: number; selected: boolean }) {
  const cls = `graph-node graph-node-${type.toLowerCase()} ${selected ? "is-selected" : ""}`;
  if (type === "ACCOUNT") return <rect className={cls} x={x - 7} y={y - 7} width={14} height={14} rx={3} />;
  if (type === "DEVICE") return <polygon className={cls} points={`${x},${y - 10} ${x + 10},${y} ${x},${y + 10} ${x - 10},${y}`} />;
  if (type === "COUNTERPARTY") return <rect className={cls} x={x - 9} y={y - 6} width={18} height={12} rx={6} />;
  return <circle className={cls} cx={x} cy={y} r={11} />;
}

export function GraphPanel({ customerId, cases }: { customerId: string; cases: { id: string; case_number: string }[] }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [depth, setDepth] = useState(2);
  const [selected, setSelected] = useState<{ kind: "node" | "edge"; key: string } | null>(null);
  const [captureCase, setCaptureCase] = useState("");
  const canView = !!user && VIEW_ROLES.includes(user.role);
  const status = useQuery({ queryKey: ["graph-status"], queryFn: fetchGraphStatus, enabled: canView });
  const built = status.data?.built === true;
  const graph = useQuery({ queryKey: ["entity-graph", customerId, depth], queryFn: () => fetchEntityGraph(customerId, depth, 300), enabled: canView && built });
  const refresh = useMutation({ mutationFn: refreshGraph, onSuccess: () => { void queryClient.invalidateQueries({ queryKey: ["graph-status"] }); void queryClient.invalidateQueries({ queryKey: ["entity-graph"] }); } });
  const capture = useMutation({ mutationFn: () => captureGraph(captureCase, customerId, depth, 300), onSuccess: () => { void queryClient.invalidateQueries({ queryKey: ["evidence"] }); void queryClient.invalidateQueries({ queryKey: ["audit"] }); } });
  const data = graph.data;
  const placed = useMemo(() => (data ? layout(data) : []), [data]);
  if (!canView) return null;
  const canRefresh = !!user && REFRESH_ROLES.includes(user.role);
  const canCapture = !!user && CAPTURE_ROLES.includes(user.role) && cases.length > 0;
  const position = new Map(placed.map((p) => [p.node.key, p]));
  const nodeOf = (key: string) => data?.nodes.find((n) => n.key === key);
  const selectedNode = selected?.kind === "node" ? nodeOf(selected.key) : undefined;
  const selectedEdge = selected?.kind === "edge" ? data?.edges.find((e) => `${e.from_key}>${e.to_key}>${e.edge_type}` === selected.key) : undefined;

  return (
    <section className="card" aria-labelledby="graph-heading">
      <div className="section-head"><div><h2 id="graph-heading">Relasi antar pihak</h2><p className="muted">Menunjukkan rekening, perangkat, dan pihak lawan yang terhubung dengan pelanggan ini.</p></div>
        {canRefresh && <button type="button" className="button-secondary" disabled={refresh.isPending} onClick={() => refresh.mutate()}>{refresh.isPending ? "Menyegarkan…" : built ? "Segarkan graf" : "Bangun graf"}</button>}</div>
      <p className="signal-notice graph-caption">{status.data?.interpretation_caption ?? "Relationships are investigation leads, not proof of wrongdoing."} Relasi hanyalah petunjuk untuk ditelusuri, bukan bukti adanya perbuatan salah.</p>
      {!!refresh.error && <p className="error" role="alert">{errorMessage(refresh.error)}</p>}
      {status.isLoading && <p role="status">Memeriksa graf…</p>}
      {status.data && !built && <div className="empty-state"><h3>Graf belum dibangun</h3><p>{canRefresh ? "Pilih “Bangun graf” untuk menyusun relasi dari data yang sudah dimuat." : "Minta analis atau pengelola data untuk membangun graf terlebih dahulu."}</p></div>}
      {built && graph.isLoading && <p role="status">Memuat relasi…</p>}
      {!!graph.error && <p className="error" role="alert">{errorMessage(graph.error)}</p>}
      {data && <>
        <div className="graph-meta">
          <span>Graf versi {data.graph_version}, disegarkan {formatDateTime(data.graph_refreshed_at)}</span>
          <label className="graph-depth">Jangkauan<select value={depth} onChange={(e) => { setDepth(Number(e.target.value)); setSelected(null); }}>{Array.from({ length: data.depth_cap }, (_, i) => i + 1).map((d) => <option key={d} value={d}>{d} langkah</option>)}</select></label>
        </div>
        {data.stale && <p className="graph-banner" role="status"><Icon name="alert" size={16} />Graf ini mungkin usang{data.transactions_since_refresh > 0 ? `: ${data.transactions_since_refresh} transaksi baru masuk setelah penyegaran terakhir` : ""}. Segarkan sebelum mengambil kesimpulan.</p>}
        {data.truncated && <p className="graph-banner" role="status"><Icon name="info" size={16} />Tampilan dipotong pada {data.nodes.length} simpul (batas {data.node_cap}). Yang ditampilkan adalah relasi berbobot terbesar.</p>}
        <div className="graph-layout">
          <svg className="graph-canvas" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={`Peta relasi: ${data.nodes.length} simpul dan ${data.edges.length} relasi`}>
            {data.edges.map((edge) => {
              const a = position.get(edge.from_key); const b = position.get(edge.to_key);
              if (!a || !b) return null;
              const key = `${edge.from_key}>${edge.to_key}>${edge.edge_type}`;
              return <line key={key} className={`graph-edge graph-edge-${edge.edge_type.toLowerCase()} ${edge.specificity_flag === "LOW_SPECIFICITY" ? "is-weak" : ""} ${selected?.key === key ? "is-selected" : ""}`}
                x1={a.x} y1={a.y} x2={b.x} y2={b.y} strokeWidth={1 + Number(edge.weight) * 3} onClick={() => setSelected({ kind: "edge", key })} />;
            })}
            {placed.map(({ node, x, y }) => <g key={node.key} className="graph-node-group" tabIndex={0} role="button" aria-label={`${NODE_LABEL[node.node_type]} ${node.label}`}
              onClick={() => setSelected({ kind: "node", key: node.key })} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setSelected({ kind: "node", key: node.key }); } }}>
              <Shape type={node.node_type} x={x} y={y} selected={selected?.key === node.key || node.depth === 0} />
              <text className="graph-label" x={x} y={y + 24} textAnchor="middle">{node.label.length > 18 ? `${node.label.slice(0, 17)}…` : node.label}</text>
            </g>)}
          </svg>
          <aside className="graph-side" aria-live="polite">
            <h3>Detail</h3>
            {!selectedNode && !selectedEdge && <p className="muted">Pilih simpul atau garis pada peta untuk melihat rinciannya.</p>}
            {selectedNode && <dl className="graph-detail"><div><dt>Jenis</dt><dd>{NODE_LABEL[selectedNode.node_type]}</dd></div><div><dt>Nama</dt><dd>{selectedNode.label}</dd></div><div><dt>Jarak dari pelanggan</dt><dd>{selectedNode.depth} langkah</dd></div><div><dt>Kelompok terhubung</dt><dd>{selectedNode.component_size > 500 ? "> 500" : selectedNode.component_size} simpul</dd></div></dl>}
            {selectedEdge && <dl className="graph-detail"><div><dt>Jenis relasi</dt><dd>{EDGE_LABEL[selectedEdge.edge_type]}</dd></div><div><dt>Pertama terlihat</dt><dd>{selectedEdge.first_seen ? formatDateTime(selectedEdge.first_seen) : "Tidak tercatat"}</dd></div><div><dt>Terakhir terlihat</dt><dd>{selectedEdge.last_seen ? formatDateTime(selectedEdge.last_seen) : "Tidak tercatat"}</dd></div><div><dt>Jumlah kemunculan</dt><dd>{selectedEdge.occurrence_count}</dd></div><div><dt>Bobot</dt><dd>{selectedEdge.weight}</dd></div><div><dt>Kekhususan</dt><dd>{selectedEdge.specificity_flag === "LOW_SPECIFICITY" ? "Rendah — konteks yang dipakai banyak pihak" : "Spesifik"}</dd></div></dl>}
            <div className="graph-legend" aria-label="Keterangan simbol"><span><i className="lg lg-customer" />Pelanggan</span><span><i className="lg lg-account" />Rekening</span><span><i className="lg lg-device" />Perangkat</span><span><i className="lg lg-counterparty" />Pihak lawan</span><span><i className="lg lg-weak" />Garis putus: kekhususan rendah</span></div>
          </aside>
        </div>
        <div className="graph-signals"><h3>Sinyal relasi</h3><ul>{data.signals.map((s) => <li key={s.signal_code}><strong>{SIGNAL_LABEL[s.signal_code] ?? s.signal_code}:</strong> {String(s.value)}<span className="muted"> — {s.description}</span></li>)}</ul></div>
        <details className="graph-table"><summary>Lihat sebagai tabel ({data.edges.length} relasi)</summary><div className="table-scroll"><table className="table"><thead><tr><th>Dari</th><th>Relasi</th><th>Ke</th><th className="num">Kemunculan</th></tr></thead><tbody>{data.edges.map((e) => <tr key={`${e.from_key}>${e.to_key}>${e.edge_type}`}><td>{nodeOf(e.from_key)?.label}</td><td>{EDGE_LABEL[e.edge_type]}{e.specificity_flag === "LOW_SPECIFICITY" ? " (kekhususan rendah)" : ""}</td><td>{nodeOf(e.to_key)?.label}</td><td className="num">{e.occurrence_count}</td></tr>)}</tbody></table></div></details>
        {canCapture && <div className="graph-capture"><label>Simpan tampilan ini sebagai bukti pada
          <select value={captureCase} onChange={(e) => setCaptureCase(e.target.value)}><option value="">Pilih pemeriksaan…</option>{cases.map((c) => <option key={c.id} value={c.id}>{c.case_number}</option>)}</select></label>
          <button type="button" disabled={!captureCase || capture.isPending} onClick={() => capture.mutate()}>{capture.isPending ? "Menyimpan…" : "Simpan sebagai bukti"}</button>
          {capture.isSuccess && <p role="status" className="graph-ok">Tangkapan graf tersimpan sebagai bukti.</p>}{!!capture.error && <p className="error" role="alert">{errorMessage(capture.error)}</p>}</div>}
      </>}
    </section>
  );
}
