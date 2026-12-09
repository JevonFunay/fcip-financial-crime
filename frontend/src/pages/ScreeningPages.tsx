import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";

import {
  confirmResult, dismissResult, escalateResult, fetchCoverage, fetchScreeningResult, fetchScreeningResults, fetchWatchlists,
  loadSampleWatchlist, openResult, startScreeningRun, uploadWatchlist,
} from "../api/screening";
import { errorMessage } from "../api/errors";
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

// Only the approved state words appear here (FR-508); labels add context, never a verdict.
export const STATE_LABEL: Record<ScreeningState, string> = {
  POTENTIAL_MATCH: "Potential match", UNDER_REVIEW: "Sedang ditinjau", POSSIBLE_MATCH: "Possible match",
  CONFIRMED_MATCH: "Confirmed match", DISMISSED_NO_MATCH: "Dismissed (no match)",
};
const LIST_TYPE: Record<string, string> = { SANCTIONS_SYNTHETIC: "Sanksi (sintetis)", PEP_SYNTHETIC: "PEP (sintetis)", INTERNAL_WATCH: "Pantauan internal (sintetis)" };
const ATTRIBUTE: Record<string, string> = { date_of_birth: "Tanggal lahir", country: "Negara", name: "Nama", name_tokens: "Bagian nama", other: "Lainnya" };
const FILTERS: { value: ScreeningState | "OPEN"; label: string }[] = [
  { value: "OPEN", label: "Belum selesai" }, { value: "POTENTIAL_MATCH", label: "Potential match" }, { value: "POSSIBLE_MATCH", label: "Possible match" },
  { value: "CONFIRMED_MATCH", label: "Confirmed match" }, { value: "DISMISSED_NO_MATCH", label: "Dismissed (no match)" },
];

export function ScreeningBadge({ state }: { state: ScreeningState }) {
  return <span className={`badge status-badge badge-${state.toLowerCase()} sc-state`}><span className="review-status-dot" aria-hidden="true" />{STATE_LABEL[state]}</span>;
}

export function ScreeningListPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);
  const [filter, setFilter] = useState<ScreeningState | "OPEN">("OPEN");
  const results = useQuery({ queryKey: ["screening-results", filter], queryFn: () => fetchScreeningResults(filter === "OPEN" ? { open_only: true } : { state: filter }) });
  const canSeeCoverage = !!user && COVERAGE_ROLES.includes(user.role);
  const coverage = useQuery({ queryKey: ["screening-coverage"], queryFn: fetchCoverage, retry: false, enabled: canSeeCoverage });
  const lists = useQuery({ queryKey: ["watchlists"], queryFn: fetchWatchlists });
  const refreshAll = () => { for (const key of ["screening-results", "screening-coverage", "watchlists"]) void queryClient.invalidateQueries({ queryKey: [key] }); };
  const sample = useMutation({ mutationFn: loadSampleWatchlist, onSuccess: refreshAll });
  const upload = useMutation({ mutationFn: (file: File) => uploadWatchlist(file, ""), onSuccess: refreshAll });
  const run = useMutation({ mutationFn: startScreeningRun, onSuccess: refreshAll });
  const active = lists.data?.find((l) => l.is_active);
  const isAdmin = user?.role === "ROLE_ADMIN";
  const canRun = !!user && RUN_ROLES.includes(user.role);
  const c = coverage.data;

  return (
    <>
      <div className="page-header"><div><p className="eyebrow">PEMERIKSAAN DAFTAR PANTAU</p><h1>Kesamaan nama dengan daftar pantau</h1><p className="page-subtitle">Sistem hanya menandai kemiripan nama. Tidak ada yang dianggap cocok sebelum dua petugas meninjaunya.</p></div></div>
      <p className="notice"><Icon name="info" size={18} />{results.data?.notice ?? "Hasil ini adalah pengamatan kemiripan nama terhadap daftar sintetis dan bukan temuan."} {results.data?.list_label}</p>

      <section className="card" aria-labelledby="sc-list-heading">
        <div className="section-head"><div><h2 id="sc-list-heading">Daftar pantau dan cakupan</h2>
          <p className="muted">{active ? `Versi ${active.version} aktif: ${active.record_count} record sintetis dari ${active.source_file_name}.` : "Belum ada daftar sintetis yang dimuat."}</p></div>
          <div className="sc-tabs">
            {isAdmin && <><button type="button" className="button-secondary" disabled={sample.isPending} onClick={() => sample.mutate()}>{sample.isPending ? "Memuat…" : "Muat daftar contoh"}</button>
              <button type="button" className="button-secondary" disabled={upload.isPending} onClick={() => fileInput.current?.click()}>Unggah CSV sintetis</button>
              <input ref={fileInput} type="file" accept=".csv,text/csv" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = ""; }} /></>}
            {canRun && <button type="button" disabled={!active || run.isPending} title={active ? undefined : "Muat daftar terlebih dahulu"} onClick={() => run.mutate()}>{run.isPending ? "Memeriksa…" : "Jalankan pemeriksaan"}</button>}
          </div></div>
        {isAdmin && <p className="signal-notice">Unggahan dinyatakan sintetis oleh pengunggah. Kolom: list_record_id, list_type, primary_name, aliases (dipisah “|”), date_of_birth, nationality, country, position_or_role, note.</p>}
        {[sample.error, upload.error, run.error].filter(Boolean).map((e, i) => <p key={i} className="error" role="alert">{errorMessage(e)}</p>)}
        {run.data && <p role="status" className="graph-ok">Pemeriksaan selesai: {run.data.screened} pihak diperiksa, {run.data.new_potential_matches} potential match baru.</p>}
        {c?.run && <div className="sc-coverage" aria-label="Cakupan pemeriksaan">
          <div><span className="muted">Termasuk lingkup</span><strong>{c.run.in_scope}</strong></div>
          <div><span className="muted">Sudah diperiksa</span><strong>{c.run.screened}</strong></div>
          <div><span className="muted">Tidak dapat diperiksa</span><strong>{c.run.not_screenable}</strong></div>
          <div><span className="muted">Belum selesai ditinjau</span><strong>{c.open_potential_matches}</strong></div>
        </div>}
        {c?.run && <p className="muted">Pemeriksaan terakhir: daftar versi {c.run.list_version}, algoritma {c.run.algorithm_version}, ambang {c.run.threshold}, {formatDateTime(c.run.created_at)}. {c.run.in_scope} = {c.run.screened} + {c.run.not_screenable}.</p>}
        {c && c.not_screenable_parties.length > 0 && <details className="graph-table"><summary>{c.not_screenable_parties.length} pihak tidak dapat diperiksa</summary><div className="table-scroll"><table className="table"><thead><tr><th>Referensi</th><th>Nama tercatat</th><th>Alasan</th></tr></thead><tbody>{c.not_screenable_parties.map((p) => <tr key={p.customer_id}><td className="mono">{p.customer_ref}</td><td>{p.full_name}</td><td>{p.reason}</td></tr>)}</tbody></table></div></details>}
        {c && c.run && c.run.screened > 0 && c.open_potential_matches === 0 && <p className="muted">Pihak yang diperiksa tanpa potential match tercatat sebagai “sudah diperiksa, tidak ada potential match” pada versi daftar ini.</p>}
        {canSeeCoverage && coverage.isSuccess && !c?.run && <p className="muted">Belum ada pemeriksaan yang dijalankan.</p>}
        {coverage.isError && <p className="error" role="alert">{errorMessage(coverage.error)}</p>}
      </section>

      <section className="card" aria-labelledby="sc-results-heading">
        <div className="section-head"><div><h2 id="sc-results-heading">Hasil pemeriksaan</h2></div><span className="review-count">{(results.data?.total ?? 0).toLocaleString("id-ID")} hasil</span></div>
        <div className="sc-tabs" role="group" aria-label="Filter status">{FILTERS.map((f) => <button key={f.value} type="button" className={filter === f.value ? "" : "button-secondary"} aria-pressed={filter === f.value} onClick={() => setFilter(f.value)}>{f.label}</button>)}</div>
        {results.isLoading && <p role="status">Memuat hasil…</p>}
        {!!results.error && <p className="error" role="alert">{errorMessage(results.error)}</p>}
        {results.data && results.data.items.length === 0 && <div className="empty-state"><h3>Tidak ada hasil untuk filter “{FILTERS.find((f) => f.value === filter)?.label}”</h3><p>{active ? "Jalankan pemeriksaan atau pilih filter lain." : "Muat daftar sintetis terlebih dahulu."}</p></div>}
        {results.data && results.data.items.length > 0 && <div className="table-scroll" tabIndex={0} role="region" aria-label="Hasil pemeriksaan daftar pantau"><table className="table"><thead><tr><th>Pelanggan</th><th>Record daftar</th><th>Jenis daftar</th><th className="num">Skor</th><th>Status</th></tr></thead><tbody>
          {results.data.items.map((r) => <tr key={r.id}><td><Link to={`/screening/${r.id}`}>{r.party.full_name}</Link><div className="review-cell-sub mono">{r.party.customer_ref}</div></td><td>{r.list_primary_name}<div className="review-cell-sub mono">{r.list_record_id} · v{r.list_version}</div></td><td>{LIST_TYPE[r.list_type] ?? r.list_type}</td><td className="num sc-score">{Number(r.combined_score).toFixed(3)}{r.high_frequency_name_flag && <div className="review-cell-sub">Nama umum</div>}</td><td><ScreeningBadge state={r.state} /></td></tr>)}</tbody></table></div>}
      </section>
    </>
  );
}

function Row({ label, left, right, match, diff }: { label: string; left?: string | null; right?: string | null; match?: boolean; diff?: boolean }) {
  return <div className={`sc-row ${match ? "is-match" : ""} ${diff ? "is-diff" : ""}`}><dt>{label}</dt><dd>{left || right || "Tidak tercatat"}</dd><span className="sc-tag">{match ? "Sama" : diff ? "Berbeda" : ""}</span></div>;
}

export function ScreeningDetailPage() {
  const { id = "" } = useParams();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["screening-result", id], queryFn: () => fetchScreeningResult(id), enabled: id !== "" });
  const [attribute, setAttribute] = useState<DiscriminatingAttribute>("date_of_birth");
  const [rationale, setRationale] = useState("");
  const [evidenceId, setEvidenceId] = useState("");
  const done = (updated: ScreeningDetail) => {
    queryClient.setQueryData(["screening-result", id], updated);
    for (const key of ["screening-results", "screening-coverage", "audit"]) void queryClient.invalidateQueries({ queryKey: [key] });
    setRationale("");
  };
  const open = useMutation({ mutationFn: () => openResult(id), onSuccess: done });
  const dismiss = useMutation({ mutationFn: () => dismissResult(id, attribute, rationale.trim()), onSuccess: done });
  const escalate = useMutation({ mutationFn: () => escalateResult(id, rationale.trim()), onSuccess: done });
  const confirm = useMutation({ mutationFn: () => confirmResult(id, rationale.trim(), evidenceId), onSuccess: done });
  if (isLoading) return <div className="card empty-state" role="status"><Icon name="clock" size={28} /><h2>Menyiapkan hasil pemeriksaan…</h2></div>;
  if (error || !data) return <div className="card review-load-error" role="alert"><h1>Hasil belum dapat dimuat</h1><p>{errorMessage(error)}</p><button type="button" className="button-secondary" onClick={() => void refetch()}>Coba lagi</button><Link to="/screening">Kembali ke daftar</Link></div>;

  const role = user?.role;
  const canReview = !!role && REVIEW_ROLES.includes(role);
  const canConfirm = !!role && CONFIRM_ROLES.includes(role);
  const rl = data.list_record;
  const matched = new Set(data.matched_attributes);
  const differing = new Set(data.differing_attributes);
  const longEnough = rationale.trim().length >= MIN_TEXT;
  const submit = (event: FormEvent, action: () => void) => { event.preventDefault(); if (longEnough) action(); };
  const mine = !!user && data.reviewer_email === user.email;
  const errors = [open.error, dismiss.error, escalate.error, confirm.error].filter(Boolean);

  return (
    <>
      <Link className="btn-link secondary review-back" to="/screening"><Icon name="arrow-left" size={16} />Kembali ke daftar</Link>
      <div className="page-header"><div><p className="eyebrow">PEMERIKSAAN DAFTAR PANTAU</p><h1>{data.party.full_name}</h1><p className="page-subtitle">Dibandingkan dengan record {rl.list_record_id} pada daftar sintetis versi {data.list_version}.</p></div><ScreeningBadge state={data.state} /></div>
      <p className="notice"><Icon name="info" size={18} />{data.notice} {data.list_label}</p>

      <section className="card" aria-labelledby="sc-compare-heading"><h2 id="sc-compare-heading">Perbandingan berdampingan</h2>
        <div className="sc-compare">
          <div className="sc-side"><h3>Pelanggan</h3><dl>
            <Row label="Nama" left={data.party.full_name} match={matched.has("name_tokens")} />
            <Row label="Tanggal lahir" left={data.party.date_of_birth} match={matched.has("date_of_birth")} diff={differing.has("date_of_birth")} />
            <Row label="Negara" left={data.party.country} match={matched.has("country")} diff={differing.has("country")} />
            <Row label="Referensi" left={data.party.customer_ref} /></dl>
            <Link to={`/entities/${data.party.customer_id}`}>Buka profil pelanggan</Link></div>
          <div className="sc-side"><h3>Record daftar sintetis</h3><dl>
            <Row label="Nama utama" left={rl.primary_name} match={matched.has("name_tokens")} />
            <Row label="Nama lain" left={rl.aliases.join(", ") || null} />
            <Row label="Tanggal lahir" left={rl.date_of_birth} match={matched.has("date_of_birth")} diff={differing.has("date_of_birth")} />
            <Row label="Negara" left={[rl.nationality, rl.country].filter(Boolean).join(" / ") || null} match={matched.has("country")} diff={differing.has("country")} />
            <Row label="Jenis daftar" left={LIST_TYPE[rl.list_type] ?? rl.list_type} />
            <Row label="Jabatan" left={rl.position_or_role} /><Row label="Catatan" left={rl.note} /></dl></div>
        </div>
        <div className="sc-scores"><span>Skor gabungan<strong>{Number(data.combined_score).toFixed(3)}</strong></span><span>Skor nama<strong>{Number(data.name_score).toFixed(3)}</strong></span><span>Skor atribut tambahan<strong>{data.secondary_score ? Number(data.secondary_score).toFixed(3) : "Tidak ada data"}</strong></span><span>Ambang<strong>{data.threshold_applied}</strong></span></div>
        <p className="muted">Algoritma {data.algorithm_version}. Atribut sama: {data.matched_attributes.map((a) => ATTRIBUTE[a] ?? a).join(", ") || "tidak ada"}. Atribut berbeda: {data.differing_attributes.map((a) => ATTRIBUTE[a] ?? a).join(", ") || "tidak ada"}.</p>
        {data.high_frequency_name_flag && <p className="graph-banner"><Icon name="alert" size={16} />Nama ini sangat umum pada data pelanggan. Beri bobot yang sesuai pada kemiripan nama saja.</p>}
      </section>

      {data.prior_decisions.length > 0 && <section className="card"><h2>Keputusan sebelumnya pada pasangan ini</h2><ul>{data.prior_decisions.map((p) => <li key={p.result_id}><ScreeningBadge state={p.state} /> daftar v{p.list_version}{p.discriminating_attribute ? `, pembeda: ${ATTRIBUTE[p.discriminating_attribute] ?? p.discriminating_attribute}` : ""}. {p.rationale}</li>)}</ul></section>}

      <section className="card" aria-labelledby="sc-trail-heading"><h2 id="sc-trail-heading">Jejak tinjauan</h2>
        <dl className="review-case-meta"><div><dt>Peninjau</dt><dd>{data.reviewer_email ?? "Belum dibuka"}</dd></div><div><dt>Diteruskan oleh</dt><dd>{data.escalated_by_email ?? "—"}</dd></div><div><dt>Dikonfirmasi oleh</dt><dd>{data.confirmed_by_email ?? "—"}</dd></div><div><dt>Ditolak oleh</dt><dd>{data.state === "DISMISSED_NO_MATCH" ? data.decided_by_email : "—"}</dd></div></dl>
        {data.review_rationale && <p><strong>Alasan:</strong> {data.review_rationale}{data.discriminating_attribute ? ` (pembeda: ${ATTRIBUTE[data.discriminating_attribute] ?? data.discriminating_attribute})` : ""}</p>}
        {data.needs_case && <p className="graph-banner"><Icon name="info" size={16} />Hasil sudah dikonfirmasi tetapi pelanggan ini belum punya pemeriksaan lanjutan. Petugas perlu membuatnya sendiri; sistem tidak membuat berkas otomatis.</p>}
      </section>

      {canReview && (data.state === "POTENTIAL_MATCH" || data.state === "UNDER_REVIEW" || data.state === "POSSIBLE_MATCH") && <section className="card review-decision-card" aria-labelledby="sc-action-heading"><h2 id="sc-action-heading">Tindakan</h2>
        <div className="sc-actions">
          {data.state === "POTENTIAL_MATCH" && <div><p>Buka hasil ini untuk mulai meninjau. Nama Anda akan tercatat sebagai peninjau.</p><button type="button" disabled={open.isPending} onClick={() => open.mutate()}>{open.isPending ? "Membuka…" : "Mulai tinjau"}</button></div>}
          {(data.state === "UNDER_REVIEW" || (data.state === "POSSIBLE_MATCH" && canConfirm)) && <form onSubmit={(e) => submit(e, () => dismiss.mutate())}>
            <strong>Nyatakan tidak sama (Dismissed)</strong>
            <label htmlFor="sc-attr">Atribut yang membedakan<select id="sc-attr" value={attribute} onChange={(e) => setAttribute(e.target.value as DiscriminatingAttribute)}><option value="date_of_birth">Tanggal lahir</option><option value="country">Negara</option><option value="name">Nama</option><option value="other">Lainnya</option></select></label>
            <label htmlFor="sc-why">Alasan (minimal {MIN_TEXT} karakter)<textarea id="sc-why" rows={3} value={rationale} onChange={(e) => setRationale(e.target.value)} /></label>
            <button type="submit" disabled={!longEnough || dismiss.isPending}>{dismiss.isPending ? "Menyimpan…" : "Simpan: tidak sama"}</button></form>}
          {data.state === "UNDER_REVIEW" && <form onSubmit={(e) => submit(e, () => escalate.mutate())}><strong>Teruskan sebagai Possible match</strong><p className="muted">Gunakan jika Anda tidak dapat menolaknya. Petugas lain yang akan mengonfirmasi atau menolak.</p>
            <label htmlFor="sc-esc">Alasan (minimal {MIN_TEXT} karakter)<textarea id="sc-esc" rows={3} value={rationale} onChange={(e) => setRationale(e.target.value)} /></label>
            <button type="submit" className="button-secondary" disabled={!longEnough || escalate.isPending}>{escalate.isPending ? "Meneruskan…" : "Teruskan"}</button>{!mine && role && !CONFIRM_ROLES.includes(role) && <p className="muted">Hasil ini dibuka petugas lain.</p>}</form>}
          {data.state === "POSSIBLE_MATCH" && canConfirm && (data.escalated_by_email === user?.email
            ? <p className="muted">Anda yang meneruskan hasil ini, sehingga konfirmasi harus dilakukan petugas lain (pemisahan tugas).</p>
            : <form onSubmit={(e) => submit(e, () => confirm.mutate())}><strong>Konfirmasi (Confirmed match)</strong>
              <label htmlFor="sc-ev">Bukti yang mendasari
                <select id="sc-ev" value={evidenceId} onChange={(e) => setEvidenceId(e.target.value)}><option value="">Pilih bukti…</option>{data.eligible_evidence.map((ev) => <option key={ev.id} value={ev.id}>{ev.case_number} · {ev.description ?? ev.file_name}</option>)}</select></label>
              {data.eligible_evidence.length === 0 && <p className="muted">Belum ada bukti pada pemeriksaan lanjutan milik pelanggan ini. Tambahkan catatan atau bukti di sana terlebih dahulu.</p>}
              <label htmlFor="sc-conf">Alasan (minimal {MIN_TEXT} karakter)<textarea id="sc-conf" rows={3} value={rationale} onChange={(e) => setRationale(e.target.value)} /></label>
              <button type="submit" disabled={!longEnough || !evidenceId || confirm.isPending}>{confirm.isPending ? "Mengonfirmasi…" : "Konfirmasi"}</button></form>)}
        </div>
        {errors.map((e, i) => <p key={i} className="error" role="alert">{errorMessage(e)}</p>)}
      </section>}
    </>
  );
}
