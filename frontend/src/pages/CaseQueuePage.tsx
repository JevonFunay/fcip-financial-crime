import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { fetchCases } from "../api/cases";
import { errorMessage } from "../api/errors";
import { Icon } from "../components/Icon";
import { StatusBadge } from "../components/StatusBadge";
import { formatDateTime } from "../format";
import type { CaseStatus } from "../types";
import "../review.css";

const FILTERS: { value: CaseStatus | ""; label: string }[] = [
  { value: "", label: "Semua" },
  { value: "OPEN", label: "Baru dibuat" },
  { value: "IN_PROGRESS", label: "Sedang diperiksa" },
  { value: "PENDING_CLOSURE", label: "Menunggu persetujuan" },
  { value: "CLOSED", label: "Ditutup" },
];

export function CaseQueuePage() {
  const [status, setStatus] = useState<CaseStatus | "">("");
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["cases", status], queryFn: () => fetchCases(status || undefined) });
  return (
    <>
      <div className="page-header"><div><p className="eyebrow">PEMERIKSAAN LANJUTAN</p><h1>Daftar pemeriksaan</h1><p className="page-subtitle">Berkas yang dibuat dari temuan yang diteruskan, dari baru dibuat sampai keputusan akhir.</p></div></div>
      <section className="card">
        <div className="section-head"><div role="group" aria-label="Filter status pemeriksaan">{FILTERS.map((item) => <button key={item.value} type="button" className={status === item.value ? "" : "button-secondary"} onClick={() => setStatus(item.value)}>{item.label}</button>)}</div><span className="review-count">{(data?.total ?? 0).toLocaleString("id-ID")} berkas</span></div>
        {isLoading && <div className="empty-state" role="status"><Icon name="clock" size={28} /><h3>Memuat daftar pemeriksaan…</h3></div>}
        {error && <div role="alert"><p className="error">{errorMessage(error)}</p><button type="button" className="button-secondary" onClick={() => void refetch()}>Coba lagi</button></div>}
        {data && data.items.length === 0 && <div className="empty-state"><Icon name="file" size={28} /><h3>Belum ada pemeriksaan</h3><p>Pemeriksaan dibuat dari temuan yang diteruskan di halaman <Link to="/alerts?status=ESCALATED">Pemeriksaan lanjutan</Link>.</p></div>}
        {data && data.items.length > 0 && <div className="table-scroll" tabIndex={0} role="region" aria-label="Daftar pemeriksaan"><table className="table"><thead><tr><th>Nomor</th><th>Status</th><th>Dibuka oleh</th><th className="num">Temuan</th><th>Diperbarui</th></tr></thead><tbody>{data.items.map((item) => <tr key={item.id}><td><Link className="mono" to={`/cases/${item.id}`}>{item.case_number}</Link></td><td><StatusBadge status={item.status} kind="case" /></td><td>{item.opened_by_email}</td><td className="num">{item.alert_count}</td><td>{formatDateTime(item.updated_at)}</td></tr>)}</tbody></table></div>}
      </section>
    </>
  );
}
