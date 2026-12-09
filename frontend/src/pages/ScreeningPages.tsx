import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { errorMessage } from "../api/errors";
import {
  confirmResult,
  dismissResult,
  escalateResult,
  fetchCoverage,
  fetchScreeningResult,
  fetchScreeningResults,
  fetchWatchlists,
  loadSampleWatchlist,
  openResult,
  startScreeningRun,
  uploadWatchlist,
} from "../api/screening";
import { Icon } from "../components/Icon";
import { useAuth } from "../context/AuthContext";
import { formatDateTime } from "../format";
import type { UserRole } from "../types";
import type { DiscriminatingAttribute, ScreeningDetail, ScreeningState } from "../types/investigate";
import "../review.css";
import "../investigate.css";

const REVIEW_ROLES: UserRole[] = ["ROLE_TRIAGE", "ROLE_INVESTIGATOR", "ROLE_SENIOR_INVESTIGATOR", "ROLE_MLRO"];
const CONFIRM_ROLES: UserRole[] = ["ROLE_SENIOR_INVESTIGATOR", "ROLE_MLRO"];
const RUN_ROLES: UserRole[] = ["ROLE_ADMIN", "ROLE_DATA_OPS", "ROLE_ANALYST", "ROLE_MLRO"];
// FRD A31: coverage is for MLRO, Auditor and Analyst (plus the operators who run it).
const COVERAGE_ROLES: UserRole[] = ["ROLE_MLRO", "ROLE_AUDITOR", "ROLE_ANALYST", "ROLE_ADMIN", "ROLE_DATA_OPS"];
const MIN_TEXT = 20;
const PAGE_SIZE = 25;

// Only the approved state words appear here (FR-508); labels add context, never a verdict.
export const STATE_LABEL: Record<ScreeningState, string> = {
  POTENTIAL_MATCH: "Potential match",
  UNDER_REVIEW: "Sedang ditinjau",
  POSSIBLE_MATCH: "Possible match",
  CONFIRMED_MATCH: "Confirmed match",
  DISMISSED_NO_MATCH: "Dismissed (no match)",
};
const LIST_TYPE: Record<string, string> = {
  SANCTIONS_SYNTHETIC: "Sanksi (sintetis)",
  PEP_SYNTHETIC: "PEP (sintetis)",
  INTERNAL_WATCH: "Pantauan internal (sintetis)",
};
const ATTRIBUTE: Record<string, string> = {
  date_of_birth: "Tanggal lahir",
  country: "Negara",
  name: "Nama",
  name_tokens: "Bagian nama",
  other: "Lainnya",
};
const FILTERS: { value: ScreeningState | "OPEN"; label: string }[] = [
  { value: "OPEN", label: "Belum selesai" },
  { value: "POTENTIAL_MATCH", label: "Potential match" },
  { value: "POSSIBLE_MATCH", label: "Possible match" },
  { value: "CONFIRMED_MATCH", label: "Confirmed match" },
  { value: "DISMISSED_NO_MATCH", label: "Dismissed (no match)" },
];

export function ScreeningBadge({ state }: { state: ScreeningState }) {
  return (
    <span className={`badge status-badge badge-${state.toLowerCase()} sc-state`}>
      <span className="review-status-dot" aria-hidden="true" />
      {STATE_LABEL[state]}
    </span>
  );
}

export function ScreeningListPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);
  const [filter, setFilter] = useState<ScreeningState | "OPEN">("OPEN");
  const [offset, setOffset] = useState(0);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadLabel, setUploadLabel] = useState("");
  const [syntheticDeclared, setSyntheticDeclared] = useState(false);

  const canRead = !!user && user.role !== "ROLE_MANAGEMENT";
  const canSeeCoverage = !!user && COVERAGE_ROLES.includes(user.role);

  useEffect(() => setOffset(0), [filter]);

  const results = useQuery({
    queryKey: ["screening-results", filter, offset],
    queryFn: () =>
      fetchScreeningResults(
        filter === "OPEN"
          ? { open_only: true, limit: PAGE_SIZE, offset }
          : { state: filter, limit: PAGE_SIZE, offset },
      ),
    enabled: canRead,
  });
  const coverage = useQuery({
    queryKey: ["screening-coverage"],
    queryFn: fetchCoverage,
    retry: false,
    enabled: canSeeCoverage,
  });
  const lists = useQuery({
    queryKey: ["watchlists"],
    queryFn: fetchWatchlists,
    enabled: canRead,
  });

  const refreshAll = () => {
    for (const key of ["screening-results", "screening-coverage", "watchlists", "audit"]) {
      void queryClient.invalidateQueries({ queryKey: [key] });
    }
  };
  const sample = useMutation({ mutationFn: loadSampleWatchlist, onSuccess: refreshAll });
  const upload = useMutation({
    mutationFn: () => uploadWatchlist(uploadFile as File, uploadLabel, syntheticDeclared),
    onSuccess: () => {
      refreshAll();
      setUploadFile(null);
      setUploadLabel("");
      setSyntheticDeclared(false);
      if (fileInput.current) fileInput.current.value = "";
    },
  });
  const run = useMutation({ mutationFn: startScreeningRun, onSuccess: refreshAll });

  const active = lists.data?.find((l) => l.is_active);
  const isAdmin = user?.role === "ROLE_ADMIN";
  const canRun = !!user && RUN_ROLES.includes(user.role);
  const c = coverage.data;

  if (!canRead) {
    return (
      <>
        <div className="page-header">
          <div>
            <p className="eyebrow">PEMERIKSAAN DAFTAR PANTAU</p>
            <h1>Kesamaan nama dengan daftar pantau</h1>
          </div>
        </div>
        <section className="card">
          <div className="empty-state">
            <Icon name="shield" size={28} />
            <h3>Akses daftar pantau dibatasi</h3>
            <p>
              Sesuai matriks hak akses FCIP, rincian pemeriksaan daftar pantau hanya tersedia untuk tim operasional,
              analis, peninjau, pemeriksa, MLRO, auditor, dan administrator.
            </p>
          </div>
        </section>
      </>
    );
  }

  return (
    <>
      <div className="page-header">
        <div>
          <p className="eyebrow">PEMERIKSAAN DAFTAR PANTAU</p>
          <h1>Kesamaan nama dengan daftar pantau</h1>
          <p className="page-subtitle">
            Sistem hanya menandai kemiripan nama. Tidak ada yang dianggap cocok sebelum dua petugas meninjaunya.
          </p>
        </div>
      </div>
      <p className="notice">
        <Icon name="info" size={18} />
        {results.data?.notice ?? "Hasil ini adalah pengamatan kemiripan nama terhadap daftar sintetis dan bukan temuan."}{" "}
        {results.data?.list_label}
      </p>

      <section className="card" aria-labelledby="sc-list-heading">
        <div className="section-head">
          <div>
            <h2 id="sc-list-heading">Daftar pantau dan cakupan</h2>
            <p className="muted">
              {active
                ? `Versi ${active.version} aktif: ${active.record_count.toLocaleString("id-ID")} record sintetis dari ${active.source_file_name}.`
                : "Belum ada daftar sintetis yang dimuat."}
            </p>
          </div>
          <div className="inline-controls">
            {isAdmin && (
              <button
                type="button"
                className="button-secondary"
                disabled={sample.isPending}
                onClick={() => sample.mutate()}
              >
                {sample.isPending ? "Memuat…" : "Muat daftar contoh"}
              </button>
            )}
            {canRun && (
              <button
                type="button"
                disabled={!active || run.isPending}
                title={active ? undefined : "Muat daftar terlebih dahulu"}
                onClick={() => run.mutate()}
              >
                {run.isPending ? "Memeriksa…" : "Jalankan pemeriksaan"}
              </button>
            )}
          </div>
        </div>

        {isAdmin && (
          <details className="sc-upload-box">
            <summary>Unggah daftar pantau CSV sintetis (Admin · FR-501)</summary>
            <p className="signal-notice">
              Kolom wajib: <span className="mono">list_record_id, list_type, primary_name</span>. Opsional:{" "}
              <span className="mono">aliases (dipisah “|”), date_of_birth, nationality, country, position_or_role, note</span>.
              Daftar nyata tanpa pernyataan sintetis akan ditolak server.
            </p>
            <form
              onSubmit={(event: FormEvent) => {
                event.preventDefault();
                if (uploadFile && syntheticDeclared && !upload.isPending) upload.mutate();
              }}
            >
              <label htmlFor="watchlist-file">
                Berkas CSV daftar pantau
                <input
                  id="watchlist-file"
                  ref={fileInput}
                  type="file"
                  accept=".csv,text/csv"
                  onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
                />
              </label>
              <label htmlFor="watchlist-label">
                Label versi (opsional)
                <input
                  id="watchlist-label"
                  value={uploadLabel}
                  onChange={(e) => setUploadLabel(e.target.value)}
                  placeholder="Contoh: Daftar uji sintetis Desember"
                />
              </label>
              <label className="inline">
                <input
                  type="checkbox"
                  checked={syntheticDeclared}
                  onChange={(e) => setSyntheticDeclared(e.target.checked)}
                />
                <span>Saya menyatakan daftar ini 100% sintetis dan bukan daftar sanksi/PEP nyata (FR-501).</span>
              </label>
              <button type="submit" disabled={!uploadFile || !syntheticDeclared || upload.isPending}>
                {upload.isPending ? "Mengunggah…" : "Unggah versi daftar"}
              </button>
            </form>
          </details>
        )}

        {[sample.error, upload.error, run.error].filter(Boolean).map((e, i) => (
          <p key={i} className="error" role="alert">{errorMessage(e)}</p>
        ))}
        {upload.isSuccess && (
          <p role="status" className="graph-ok">Daftar pantau sintetis berhasil diunggah dan diaktifkan.</p>
        )}
        {run.data && (
          <p role="status" className="graph-ok">
            Pemeriksaan selesai: {run.data.screened.toLocaleString("id-ID")} pihak diperiksa,{" "}
            {run.data.new_potential_matches.toLocaleString("id-ID")} potential match baru.
          </p>
        )}

        {c?.run && (
          <div className="sc-coverage" aria-label="Cakupan pemeriksaan">
            <div><span className="muted">Termasuk lingkup</span><strong>{c.run.in_scope.toLocaleString("id-ID")}</strong></div>
            <div><span className="muted">Sudah diperiksa</span><strong>{c.run.screened.toLocaleString("id-ID")}</strong></div>
            <div><span className="muted">Tidak dapat diperiksa</span><strong>{c.run.not_screenable.toLocaleString("id-ID")}</strong></div>
            <div><span className="muted">Belum selesai ditinjau</span><strong>{c.open_potential_matches.toLocaleString("id-ID")}</strong></div>
          </div>
        )}
        {c?.run && (
          <p className="muted small">
            Pemeriksaan terakhir: daftar versi {c.run.list_version}, algoritma {c.run.algorithm_version}, ambang{" "}
            {c.run.threshold}, {formatDateTime(c.run.created_at)}. Rekonsiliasi cakupan: {c.run.in_scope} ={" "}
            {c.run.screened} + {c.run.not_screenable}.
          </p>
        )}
        {c && c.not_screenable_parties.length > 0 && (
          <details className="graph-table">
            <summary>{c.not_screenable_parties.length} pihak tidak dapat diperiksa</summary>
            <div className="table-scroll">
              <table className="table">
                <thead><tr><th>Referensi</th><th>Nama tercatat</th><th>Alasan</th></tr></thead>
                <tbody>
                  {c.not_screenable_parties.map((p) => (
                    <tr key={p.customer_id}>
                      <td className="mono">{p.customer_ref}</td>
                      <td>{p.full_name}</td>
                      <td>{p.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        )}
        {c && c.run && c.run.screened > 0 && c.open_potential_matches === 0 && (
          <p className="muted small">
            Pihak yang diperiksa tanpa potential match tercatat sebagai “sudah diperiksa, tidak ada potential match”
            pada versi daftar ini.
          </p>
        )}
        {canSeeCoverage && coverage.isSuccess && !c?.run && <p className="muted">Belum ada pemeriksaan yang dijalankan.</p>}
        {coverage.isError && <p className="error" role="alert">{errorMessage(coverage.error)}</p>}
      </section>

      <section className="card" aria-labelledby="sc-results-heading">
        <div className="section-head">
          <div><h2 id="sc-results-heading">Hasil pemeriksaan</h2></div>
          <span className="review-count">{(results.data?.total ?? 0).toLocaleString("id-ID")} hasil</span>
        </div>
        <div className="review-status-filters" role="group" aria-label="Filter status">
          {FILTERS.map((f) => (
            <button
              key={f.value}
              type="button"
              className={`button-secondary ${filter === f.value ? "is-selected" : ""}`}
              aria-pressed={filter === f.value}
              onClick={() => setFilter(f.value)}
            >
              {f.label}
            </button>
          ))}
        </div>
        {results.isLoading && <p className="loading-text" role="status">Memuat hasil…</p>}
        {!!results.error && <p className="error" role="alert">{errorMessage(results.error)}</p>}
        {results.data && results.data.items.length === 0 && (
          <div className="empty-state">
            <Icon name="shield" size={28} />
            <h3>Tidak ada hasil untuk filter “{FILTERS.find((f) => f.value === filter)?.label}”</h3>
            <p>{active ? "Jalankan pemeriksaan atau pilih filter lain." : "Muat daftar sintetis terlebih dahulu."}</p>
          </div>
        )}
        {results.data && results.data.items.length > 0 && (
          <>
            <div className="table-scroll" tabIndex={0} role="region" aria-label="Hasil pemeriksaan daftar pantau">
              <table className="table">
                <thead>
                  <tr>
                    <th>Pelanggan</th>
                    <th>Record daftar</th>
                    <th>Jenis daftar</th>
                    <th className="num">Skor</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {results.data.items.map((r) => (
                    <tr key={r.id}>
                      <td>
                        <Link to={`/screening/${r.id}`}><strong>{r.party.full_name}</strong></Link>
                        <div className="review-cell-sub mono">{r.party.customer_ref}</div>
                      </td>
                      <td>
                        {r.list_primary_name}
                        <div className="review-cell-sub mono">{r.list_record_id} · v{r.list_version}</div>
                      </td>
                      <td>{LIST_TYPE[r.list_type] ?? r.list_type}</td>
                      <td className="num sc-score">
                        {Number(r.combined_score).toFixed(3)}
                        {r.high_frequency_name_flag && <div className="review-cell-sub">Nama umum</div>}
                      </td>
                      <td><ScreeningBadge state={r.state} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {results.data.total > PAGE_SIZE && (
              <div className="pager review-pager" aria-label="Halaman hasil screening">
                <span className="muted">
                  Menampilkan {(offset + 1).toLocaleString("id-ID")}–
                  {Math.min(offset + results.data.items.length, results.data.total).toLocaleString("id-ID")} dari{" "}
                  {results.data.total.toLocaleString("id-ID")} hasil
                </span>
                <div className="review-pager-controls">
                  <button
                    type="button"
                    className="button-secondary"
                    disabled={offset === 0 || results.isFetching}
                    onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                  >
                    <Icon name="arrow-left" size={15} />Sebelumnya
                  </button>
                  <button
                    type="button"
                    className="button-secondary"
                    disabled={offset + PAGE_SIZE >= results.data.total || results.isFetching}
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

function Row({
  label,
  left,
  right,
  match,
  diff,
}: {
  label: string;
  left?: string | null;
  right?: string | null;
  match?: boolean;
  diff?: boolean;
}) {
  return (
    <div className={`sc-row ${match ? "is-match" : ""} ${diff ? "is-diff" : ""}`}>
      <dt>{label}</dt>
      <dd>{left || right || "Tidak tercatat"}</dd>
      <span className="sc-tag">{match ? "Sama" : diff ? "Berbeda" : ""}</span>
    </div>
  );
}

export function ScreeningDetailPage() {
  const { id = "" } = useParams();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["screening-result", id],
    queryFn: () => fetchScreeningResult(id),
    enabled: id !== "",
  });

  const [attribute, setAttribute] = useState<DiscriminatingAttribute>("date_of_birth");
  const [dismissRationale, setDismissRationale] = useState("");
  const [escalateRationale, setEscalateRationale] = useState("");
  const [confirmRationale, setConfirmRationale] = useState("");
  const [evidenceId, setEvidenceId] = useState("");

  const done = (updated: ScreeningDetail) => {
    queryClient.setQueryData(["screening-result", id], updated);
    for (const key of ["screening-results", "screening-coverage", "audit", "case", "report-draft"]) {
      void queryClient.invalidateQueries({ queryKey: [key] });
    }
    setDismissRationale("");
    setEscalateRationale("");
    setConfirmRationale("");
  };

  const open = useMutation({ mutationFn: () => openResult(id), onSuccess: done });
  const dismiss = useMutation({
    mutationFn: () => dismissResult(id, attribute, dismissRationale.trim()),
    onSuccess: done,
  });
  const escalate = useMutation({
    mutationFn: () => escalateResult(id, escalateRationale.trim()),
    onSuccess: done,
  });
  const confirm = useMutation({
    mutationFn: () => confirmResult(id, confirmRationale.trim(), evidenceId),
    onSuccess: done,
  });

  if (isLoading) {
    return (
      <div className="card empty-state" role="status">
        <Icon name="clock" size={28} />
        <h2>Menyiapkan hasil pemeriksaan…</h2>
      </div>
    );
  }
  if (error || !data) {
    return (
      <div className="card review-load-error" role="alert">
        <h1>Hasil belum dapat dimuat</h1>
        <p>{errorMessage(error)}</p>
        <button type="button" className="button-secondary" onClick={() => void refetch()}>Coba lagi</button>
        <Link to="/screening">Kembali ke daftar</Link>
      </div>
    );
  }

  const role = user?.role;
  const canReview = !!role && REVIEW_ROLES.includes(role);
  const canConfirm = !!role && CONFIRM_ROLES.includes(role);
  const rl = data.list_record;
  const matched = new Set(data.matched_attributes);
  const differing = new Set(data.differing_attributes);
  const mine = !!user && data.reviewer_email === user.email;
  const canActOnUnderReview = mine || canConfirm;
  const dismissShort = dismissRationale.trim().length < MIN_TEXT;
  const escalateShort = escalateRationale.trim().length < MIN_TEXT;
  const confirmShort = confirmRationale.trim().length < MIN_TEXT;
  const errors = [open.error, dismiss.error, escalate.error, confirm.error].filter(Boolean);

  return (
    <>
      <Link className="btn-link secondary review-back" to="/screening">
        <Icon name="arrow-left" size={16} />Kembali ke daftar
      </Link>
      <div className="page-header">
        <div>
          <p className="eyebrow">PEMERIKSAAN DAFTAR PANTAU</p>
          <h1>{data.party.full_name}</h1>
          <p className="page-subtitle">
            Dibandingkan dengan record {rl.list_record_id} pada daftar sintetis versi {data.list_version}.
          </p>
        </div>
        <ScreeningBadge state={data.state} />
      </div>
      <p className="notice"><Icon name="info" size={18} />{data.notice} {data.list_label}</p>

      <section className="card" aria-labelledby="sc-compare-heading">
        <h2 id="sc-compare-heading">Perbandingan berdampingan</h2>
        <div className="sc-compare">
          <div className="sc-side">
            <h3>Pelanggan</h3>
            <dl>
              <Row label="Nama" left={data.party.full_name} match={matched.has("name_tokens")} />
              <Row
                label="Tanggal lahir"
                left={data.party.date_of_birth}
                match={matched.has("date_of_birth")}
                diff={differing.has("date_of_birth")}
              />
              <Row
                label="Negara"
                left={data.party.country}
                match={matched.has("country")}
                diff={differing.has("country")}
              />
              <Row label="Referensi" left={data.party.customer_ref} />
            </dl>
            <Link className="btn-link secondary" to={`/entities/${data.party.customer_id}`}>
              Buka profil pelanggan<Icon name="arrow-right" size={15} />
            </Link>
          </div>
          <div className="sc-side">
            <h3>Record daftar sintetis</h3>
            <dl>
              <Row label="Nama utama" left={rl.primary_name} match={matched.has("name_tokens")} />
              <Row label="Nama lain" left={rl.aliases.join(", ") || null} />
              <Row
                label="Tanggal lahir"
                left={rl.date_of_birth}
                match={matched.has("date_of_birth")}
                diff={differing.has("date_of_birth")}
              />
              <Row
                label="Negara"
                left={[rl.nationality, rl.country].filter(Boolean).join(" / ") || null}
                match={matched.has("country")}
                diff={differing.has("country")}
              />
              <Row label="Jenis daftar" left={LIST_TYPE[rl.list_type] ?? rl.list_type} />
              <Row label="Jabatan" left={rl.position_or_role} />
              <Row label="Catatan" left={rl.note} />
            </dl>
          </div>
        </div>
        <div className="sc-scores">
          <span>Skor gabungan<strong>{Number(data.combined_score).toFixed(3)}</strong></span>
          <span>Skor nama<strong>{Number(data.name_score).toFixed(3)}</strong></span>
          <span>
            Skor atribut tambahan
            <strong>{data.secondary_score ? Number(data.secondary_score).toFixed(3) : "Tidak ada data"}</strong>
          </span>
          <span>Ambang<strong>{data.threshold_applied}</strong></span>
        </div>
        <p className="muted small">
          Algoritma {data.algorithm_version}. Atribut sama:{" "}
          {data.matched_attributes.map((a) => ATTRIBUTE[a] ?? a).join(", ") || "tidak ada"}. Atribut berbeda:{" "}
          {data.differing_attributes.map((a) => ATTRIBUTE[a] ?? a).join(", ") || "tidak ada"}.
        </p>
        {data.high_frequency_name_flag && (
          <p className="graph-banner">
            <Icon name="alert" size={16} />
            Nama ini sangat umum pada data pelanggan. Beri bobot yang sesuai pada kemiripan nama saja.
          </p>
        )}
      </section>

      {data.prior_decisions.length > 0 && (
        <section className="card">
          <h2>Keputusan sebelumnya pada pasangan ini</h2>
          <ul className="sc-prior-list">
            {data.prior_decisions.map((p) => (
              <li key={p.result_id}>
                <ScreeningBadge state={p.state} /> daftar v{p.list_version}
                {p.discriminating_attribute ? `, pembeda: ${ATTRIBUTE[p.discriminating_attribute] ?? p.discriminating_attribute}` : ""}.{" "}
                {p.rationale}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="card" aria-labelledby="sc-trail-heading">
        <div className="section-head">
          <div><h2 id="sc-trail-heading">Jejak tinjauan</h2></div>
          {data.correlation_id && (
            <Link className="btn-link secondary" to={`/audit?correlation_id=${data.correlation_id}`}>
              Buka riwayat aktivitas<Icon name="arrow-right" size={15} />
            </Link>
          )}
        </div>
        <dl className="review-case-meta">
          <div><dt>Peninjau</dt><dd>{data.reviewer_email ?? "Belum dibuka"}</dd></div>
          <div><dt>Diteruskan oleh</dt><dd>{data.escalated_by_email ?? "—"}</dd></div>
          <div><dt>Dikonfirmasi oleh</dt><dd>{data.confirmed_by_email ?? "—"}</dd></div>
          <div>
            <dt>Ditolak oleh</dt>
            <dd>{data.state === "DISMISSED_NO_MATCH" ? data.decided_by_email ?? "—" : "—"}</dd>
          </div>
        </dl>
        {data.review_rationale && (
          <div className="review-recorded-reason">
            <span className="eyebrow">ALASAN TERCATAT</span>
            <p>
              {data.review_rationale}
              {data.discriminating_attribute
                ? ` (atribut pembeda: ${ATTRIBUTE[data.discriminating_attribute] ?? data.discriminating_attribute})`
                : ""}
            </p>
          </div>
        )}
        {data.needs_case && (
          <p className="graph-banner" style={{ marginTop: "var(--space-4)" }}>
            <Icon name="info" size={16} />
            <span>
              Hasil sudah dikonfirmasi tetapi pelanggan ini belum punya pemeriksaan lanjutan. Petugas perlu membuatnya
              sendiri; sistem tidak membuat berkas otomatis.{" "}
              <Link to={`/entities/${data.party.customer_id}`}>Buka profil pelanggan</Link>
            </span>
          </p>
        )}
      </section>

      {canReview &&
        (data.state === "POTENTIAL_MATCH" || data.state === "UNDER_REVIEW" || data.state === "POSSIBLE_MATCH") && (
          <section className="card review-decision-card" aria-labelledby="sc-action-heading">
            <span className="review-step-label">TINDAK LANJUT DAFTAR PANTAU</span>
            <h2 id="sc-action-heading">Tindakan</h2>
            <div className="sc-actions">
              {data.state === "POTENTIAL_MATCH" && (
                <div className="stack">
                  <p className="muted">Buka hasil ini untuk mulai meninjau. Nama Anda akan tercatat sebagai peninjau.</p>
                  <button type="button" disabled={open.isPending} onClick={() => open.mutate()}>
                    {open.isPending ? "Membuka…" : "Mulai tinjau"}
                  </button>
                </div>
              )}

              {data.state === "UNDER_REVIEW" && !canActOnUnderReview && (
                <p className="notice">
                  <Icon name="info" size={18} />
                  Hasil ini sedang ditinjau oleh <strong>{data.reviewer_email}</strong>. Hanya peninjau tersebut,
                  penanggung jawab pemeriksaan, atau penanggung jawab kepatuhan yang dapat menyelesaikannya.
                </p>
              )}

              {((data.state === "UNDER_REVIEW" && canActOnUnderReview) ||
                (data.state === "POSSIBLE_MATCH" && canConfirm)) && (
                <form
                  onSubmit={(e: FormEvent) => {
                    e.preventDefault();
                    if (!dismissShort && !dismiss.isPending) dismiss.mutate();
                  }}
                >
                  <strong>Nyatakan tidak sama (Dismissed)</strong>
                  <label htmlFor="sc-attr">
                    Atribut yang membedakan
                    <select
                      id="sc-attr"
                      value={attribute}
                      onChange={(e) => setAttribute(e.target.value as DiscriminatingAttribute)}
                    >
                      <option value="date_of_birth">Tanggal lahir</option>
                      <option value="country">Negara</option>
                      <option value="name">Nama</option>
                      <option value="other">Lainnya</option>
                    </select>
                  </label>
                  <label htmlFor="sc-why">
                    Alasan penolakan
                    <textarea
                      id="sc-why"
                      rows={3}
                      value={dismissRationale}
                      onChange={(e) => setDismissRationale(e.target.value)}
                      placeholder="Jelaskan atribut pembeda antara pelanggan dan record daftar…"
                    />
                  </label>
                  <div className="review-reason-guidance">
                    <span>Minimal {MIN_TEXT} karakter.</span>
                    <span className={dismissShort ? "muted" : "ok"} aria-live="polite">
                      {dismissRationale.trim().length}/{MIN_TEXT}
                    </span>
                  </div>
                  <button type="submit" disabled={dismissShort || dismiss.isPending}>
                    {dismiss.isPending ? "Menyimpan…" : "Simpan: tidak sama"}
                  </button>
                </form>
              )}

              {data.state === "UNDER_REVIEW" && canActOnUnderReview && (
                <form
                  onSubmit={(e: FormEvent) => {
                    e.preventDefault();
                    if (!escalateShort && !escalate.isPending) escalate.mutate();
                  }}
                >
                  <strong>Teruskan sebagai Possible match</strong>
                  <p className="muted small">
                    Gunakan jika kemiripan belum dapat dikesampingkan. Petugas kedua (Pemeriksa Senior / MLRO) yang akan
                    mengonfirmasi atau menolak.
                  </p>
                  <label htmlFor="sc-esc">
                    Alasan penerusan
                    <textarea
                      id="sc-esc"
                      rows={3}
                      value={escalateRationale}
                      onChange={(e) => setEscalateRationale(e.target.value)}
                      placeholder="Jelaskan kemiripan yang masih perlu ditelaah pihak kedua…"
                    />
                  </label>
                  <div className="review-reason-guidance">
                    <span>Minimal {MIN_TEXT} karakter.</span>
                    <span className={escalateShort ? "muted" : "ok"} aria-live="polite">
                      {escalateRationale.trim().length}/{MIN_TEXT}
                    </span>
                  </div>
                  <button type="submit" className="button-secondary" disabled={escalateShort || escalate.isPending}>
                    {escalate.isPending ? "Meneruskan…" : "Teruskan sebagai Possible match"}
                  </button>
                </form>
              )}

              {data.state === "POSSIBLE_MATCH" && !canConfirm && (
                <p className="muted">
                  Menunggu pemeriksaan kedua oleh Penanggung jawab pemeriksaan atau Penanggung jawab kepatuhan (MLRO).
                </p>
              )}

              {data.state === "POSSIBLE_MATCH" &&
                canConfirm &&
                (data.escalated_by_email === user?.email ? (
                  <p className="notice">
                    <Icon name="info" size={18} />
                    Anda yang meneruskan hasil ini, sehingga konfirmasi harus dilakukan petugas lain (prinsip pemisahan
                    tugas).
                  </p>
                ) : (
                  <form
                    onSubmit={(e: FormEvent) => {
                      e.preventDefault();
                      if (!confirmShort && evidenceId && !confirm.isPending) confirm.mutate();
                    }}
                  >
                    <strong>Konfirmasi (Confirmed match)</strong>
                    <label htmlFor="sc-ev">
                      Bukti yang mendasari (wajib dari pemeriksaan pelanggan ini)
                      <select id="sc-ev" value={evidenceId} onChange={(e) => setEvidenceId(e.target.value)}>
                        <option value="">Pilih bukti…</option>
                        {data.eligible_evidence.map((ev) => (
                          <option key={ev.id} value={ev.id}>
                            {ev.case_number} · {ev.description ?? ev.file_name}
                          </option>
                        ))}
                      </select>
                    </label>
                    {data.eligible_evidence.length === 0 && (
                      <p className="muted small">
                        Belum ada bukti pada pemeriksaan lanjutan milik pelanggan ini. Tambahkan catatan atau bukti di
                        pemeriksaan tersebut terlebih dahulu, atau lihat{" "}
                        <Link to={`/entities/${data.party.customer_id}`}>profil pelanggan</Link>.
                      </p>
                    )}
                    <label htmlFor="sc-conf">
                      Alasan konfirmasi
                      <textarea
                        id="sc-conf"
                        rows={3}
                        value={confirmRationale}
                        onChange={(e) => setConfirmRationale(e.target.value)}
                        placeholder="Jelaskan dasar konfirmasi kecocokan berdasarkan bukti yang dipilih…"
                      />
                    </label>
                    <div className="review-reason-guidance">
                      <span>Minimal {MIN_TEXT} karakter.</span>
                      <span className={confirmShort ? "muted" : "ok"} aria-live="polite">
                        {confirmRationale.trim().length}/{MIN_TEXT}
                      </span>
                    </div>
                    <button type="submit" disabled={confirmShort || !evidenceId || confirm.isPending}>
                      {confirm.isPending ? "Mengonfirmasi…" : "Konfirmasi kecocokan"}
                    </button>
                  </form>
                ))}
            </div>
            {errors.map((e, i) => (
              <p key={i} className="error" role="alert">{errorMessage(e)}</p>
            ))}
          </section>
        )}
    </>
  );
}
