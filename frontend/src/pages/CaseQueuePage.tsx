import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { fetchCases } from "../api/cases";
import { errorMessage } from "../api/errors";
import { OUTCOMES, parseReason } from "../caseOutcome";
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
const PAGE_SIZE = 25;

export function CaseQueuePage() {
  const [status, setStatus] = useState<CaseStatus | "">("");
  const [offset, setOffset] = useState(0);
  useEffect(() => setOffset(0), [status]);

  const { data, isLoading, isFetching, error, refetch } = useQuery({
    queryKey: ["cases", status, offset],
    queryFn: () => fetchCases(status || undefined, { limit: PAGE_SIZE, offset }),
  });

  return (
    <>
      <div className="page-header">
        <div>
          <p className="eyebrow">PEMERIKSAAN LANJUTAN</p>
          <h1>Daftar pemeriksaan</h1>
          <p className="page-subtitle">
            Berkas yang dibuat dari temuan yang diteruskan, dari pemeriksaan bukti sampai keputusan akhir dan draf laporan.
          </p>
        </div>
        <Link className="btn-link secondary" to="/alerts?status=ESCALATED">
          Lihat temuan diteruskan<Icon name="arrow-right" size={16} />
        </Link>
      </div>
      <section className="card">
        <div className="section-head">
          <div>
            <h2>Berkas pemeriksaan</h2>
            <p className="muted">Pilih status untuk memantau berkas yang sedang berjalan atau menunggu persetujuan empat mata.</p>
          </div>
          <span className="review-count">{(data?.total ?? 0).toLocaleString("id-ID")} berkas</span>
        </div>
        <div className="review-status-filters" role="group" aria-label="Filter status pemeriksaan">
          {FILTERS.map((item) => (
            <button
              key={item.value}
              type="button"
              className={`button-secondary ${status === item.value ? "is-selected" : ""}`}
              aria-pressed={status === item.value}
              onClick={() => setStatus(item.value)}
            >
              {item.label}
            </button>
          ))}
        </div>

        {isLoading && (
          <div className="empty-state" role="status">
            <Icon name="clock" size={28} />
            <h3>Memuat daftar pemeriksaan…</h3>
          </div>
        )}
        {error && (
          <div className="review-load-error" role="alert">
            <p>{errorMessage(error)}</p>
            <button type="button" className="button-secondary" onClick={() => void refetch()}>Coba lagi</button>
          </div>
        )}
        {data && data.items.length === 0 && (
          <div className="empty-state">
            <Icon name="file" size={28} />
            <h3>Belum ada pemeriksaan pada filter ini</h3>
            <p>
              Pemeriksaan dibuat dari temuan yang diteruskan di halaman{" "}
              <Link to="/alerts?status=ESCALATED">Perlu ditinjau</Link>.
            </p>
          </div>
        )}
        {data && data.items.length > 0 && (
          <>
            <div className="table-scroll" tabIndex={0} role="region" aria-label="Daftar pemeriksaan">
              <table className="table">
                <thead>
                  <tr>
                    <th>Nomor</th>
                    <th>Status</th>
                    <th>Keputusan</th>
                    <th>Dibuka oleh</th>
                    <th>Penugasan</th>
                    <th className="num">Temuan</th>
                    <th>Diperbarui</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((item) => {
                    const parsed = parseReason(item.closed_reason ?? null);
                    const outcomeLabel = OUTCOMES.find((o) => o.value === parsed.outcome)?.label;
                    return (
                      <tr key={item.id}>
                        <td><Link className="mono" style={{ whiteSpace: "nowrap" }} to={`/cases/${item.id}`}><strong>{item.case_number}</strong></Link></td>
                        <td><StatusBadge status={item.status} kind="case" /></td>
                        <td>{outcomeLabel ?? <span className="muted">Belum diputuskan</span>}</td>
                        <td>{item.opened_by_email}</td>
                        <td>{item.assigned_to_email ?? <span className="muted">Belum ditugaskan</span>}</td>
                        <td className="num">{item.alert_count.toLocaleString("id-ID")}</td>
                        <td>{formatDateTime(item.updated_at)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {data.total > PAGE_SIZE && (
              <div className="pager review-pager" aria-label="Halaman daftar pemeriksaan">
                <span className="muted">
                  Menampilkan {(offset + 1).toLocaleString("id-ID")}–
                  {Math.min(offset + data.items.length, data.total).toLocaleString("id-ID")} dari{" "}
                  {data.total.toLocaleString("id-ID")} berkas
                </span>
                <div className="review-pager-controls">
                  <button
                    type="button"
                    className="button-secondary"
                    disabled={offset === 0 || isFetching}
                    onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                  >
                    <Icon name="arrow-left" size={15} />Sebelumnya
                  </button>
                  <button
                    type="button"
                    className="button-secondary"
                    disabled={offset + PAGE_SIZE >= data.total || isFetching}
                    onClick={() => setOffset(offset + PAGE_SIZE)}
                  >
                    Berikutnya<Icon name="arrow-right" size={15} />
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </section>
    </>
  );
}
