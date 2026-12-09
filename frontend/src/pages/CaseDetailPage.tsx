import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { addNote, approveClosure, fetchCase, fetchEvidence, fetchReportDraft, rejectClosure, startCase, submitClosure } from "../api/cases";
import { errorMessage } from "../api/errors";
import { Icon } from "../components/Icon";
import { NarrativePanel } from "../components/NarrativePanel";
import { SignalNotice, SIGNAL_NOTICE } from "../components/Notices";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import { composeReason, type CaseOutcome, OUTCOMES, parseReason } from "../caseOutcome";
import { patternSummary, patternTitle } from "../explanations";
import { formatDateTime } from "../format";
import type { CaseDetail, CaseStatus, UserRole } from "../types";
import "../review.css";

const CASE_HELP: Record<CaseStatus, string> = {
  OPEN: "Berkas pemeriksaan telah dibuat. Buka temuan terkait untuk memahami informasi yang perlu diperiksa.",
  IN_PROGRESS: "Pemeriksaan sedang berlangsung. Baca temuan terkait dan riwayat aktivitas untuk mengikuti penanganannya.",
  PENDING_CLOSURE: "Penutupan telah diajukan dan menunggu pemeriksaan oleh pihak yang berwenang.",
  CLOSED: "Pemeriksaan sudah ditutup. Temuan dan riwayatnya tetap dapat dibaca.",
  REOPENED: "Berkas pemeriksaan telah dibuka kembali untuk ditindaklanjuti.",
  ESCALATED: "Pemeriksaan telah diteruskan untuk penanganan berikutnya.",
  REFERRED: "Pemeriksaan telah dirujuk untuk penanganan berikutnya.",
};

const MIN_TEXT = 20;
const START_ROLES: UserRole[] = ["ROLE_INVESTIGATOR", "ROLE_SENIOR_INVESTIGATOR", "ROLE_MLRO"];
const MAKER_ROLES: UserRole[] = ["ROLE_INVESTIGATOR", "ROLE_SENIOR_INVESTIGATOR"];
const CHECKER_ROLES: UserRole[] = ["ROLE_SENIOR_INVESTIGATOR", "ROLE_MLRO"];
const NOTE_ROLES: UserRole[] = ["ROLE_INVESTIGATOR", "ROLE_SENIOR_INVESTIGATOR", "ROLE_MLRO", "ROLE_TRIAGE", "ROLE_ADMIN"];

export function CaseDetailPage() {
  const { id = "" } = useParams();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["case", id], queryFn: () => fetchCase(id), enabled: id !== "" });
  const evidence = useQuery({ queryKey: ["evidence", id], queryFn: () => fetchEvidence(id), enabled: id !== "" });
  const [outcome, setOutcome] = useState<CaseOutcome>("NOT_SUSPICIOUS");
  const [reason, setReason] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [note, setNote] = useState("");
  const [showDraft, setShowDraft] = useState(false);
  const draft = useQuery({ queryKey: ["report-draft", id, data?.updated_at], queryFn: () => fetchReportDraft(id), enabled: showDraft && id !== "" });
  function refreshAfter(updated: CaseDetail) {
    queryClient.setQueryData(["case", id], updated);
    for (const key of ["cases", "audit", "overview"]) void queryClient.invalidateQueries({ queryKey: [key] });
  }
  const start = useMutation({ mutationFn: () => startCase(id), onSuccess: refreshAfter });
  const submit = useMutation({ mutationFn: () => submitClosure(id, composeReason(outcome, reason)), onSuccess: (updated) => { refreshAfter(updated); setReason(""); } });
  const approve = useMutation({ mutationFn: () => approveClosure(id), onSuccess: refreshAfter });
  const reject = useMutation({ mutationFn: () => rejectClosure(id, rejectReason.trim()), onSuccess: (updated) => { refreshAfter(updated); setRejectReason(""); } });
  const saveNote = useMutation({
    mutationFn: () => addNote(id, note.trim()),
    onSuccess: () => { setNote(""); void queryClient.invalidateQueries({ queryKey: ["evidence", id] }); void queryClient.invalidateQueries({ queryKey: ["audit"] }); },
  });
  if (isLoading) return <div className="card empty-state" role="status"><Icon name="clock" size={28} /><h2>Menyiapkan berkas pemeriksaan…</h2><p>Mengambil ringkasan dan temuan yang terkait.</p></div>;
  if (error || !data) return <div className="card review-load-error" role="alert"><h1>Pemeriksaan belum dapat dimuat</h1><p>{errorMessage(error)}</p><button type="button" className="button-secondary" onClick={() => void refetch()}>Coba lagi</button><Link to="/alerts">Kembali ke daftar temuan</Link></div>;

  return (
    <>
      <Link className="btn-link secondary review-back" to="/alerts"><Icon name="arrow-left" size={16} />Kembali ke daftar temuan</Link>
      <div className="page-header"><div><p className="eyebrow">PEMERIKSAAN LANJUTAN</p><h1>{data.case_number}</h1><p className="page-subtitle">Satu berkas untuk menelusuri temuan yang memerlukan pemeriksaan lebih lanjut.</p></div><StatusBadge status={data.status} kind="case" /></div>
      <div className="review-case-overview">
        <section className="card review-case-story"><span className="review-story-icon"><Icon name="file" size={27} /></span><div><h2>Posisi pemeriksaan saat ini</h2><p>{CASE_HELP[data.status]}</p><dl className="review-case-meta"><div><dt>Dibuka oleh</dt><dd>{data.opened_by_email}</dd></div><div><dt>Penugasan</dt><dd>{data.assigned_to ? "Sudah ditugaskan ke petugas" : "Belum ditugaskan"}</dd></div><div><dt>Terakhir diperbarui</dt><dd>{formatDateTime(data.updated_at)}</dd></div></dl></div></section>
        <section className="card review-case-history"><Icon name="history" size={24} /><h2>Ikuti jejak penanganan</h2><p>Riwayat aktivitas mencatat perubahan status dan tindakan agar keputusan dapat ditelusuri.</p><Link className="btn-link secondary" to={`/audit?correlation_id=${data.correlation_id}`}>Buka riwayat pemeriksaan<Icon name="arrow-right" size={16} /></Link></section>
      </div>
      <section className="card review-decision-card" aria-labelledby="case-action-heading">
        <span className="review-step-label">TINDAK LANJUT PEMERIKSAAN</span><h2 id="case-action-heading">Putuskan hasil pemeriksaan</h2>
        <CaseActions data={data} role={user?.role} userId={user?.id} outcome={outcome} setOutcome={setOutcome} reason={reason} setReason={setReason} rejectReason={rejectReason} setRejectReason={setRejectReason}
          start={start} submit={submit} approve={approve} reject={reject} />
      </section>
      <section className="card" aria-labelledby="case-evidence-heading">
        <div className="section-head"><div><h2 id="case-evidence-heading">Catatan dan bukti pemeriksaan</h2><p className="muted">Catatan bersifat tambah-saja: tidak dapat diubah atau dihapus setelah disimpan.</p></div><span className="review-count">{(evidence.data?.total ?? 0).toLocaleString("id-ID")} item</span></div>
        {evidence.isError && <p className="error" role="alert">{errorMessage(evidence.error)}</p>}
        {evidence.data && evidence.data.items.length === 0 && <div className="empty-state"><h3>Belum ada catatan</h3><p>Tambahkan temuan pemeriksaan agar keputusan dapat ditelusuri.</p></div>}
        {evidence.data && evidence.data.items.length > 0 && <ol className="review-finding-list">{evidence.data.items.map((item) => <li key={item.id}><article className="review-finding"><div className="review-finding-main"><div className="review-finding-meta"><span>{item.uploaded_by_email}</span><span>{formatDateTime(item.created_at)}</span></div><p>{item.description ?? item.file_name}</p>{item.file_hash && <div className="review-finding-foot"><span className="mono">SHA-256 {item.file_hash.slice(0, 16)}…</span></div>}</div></article></li>)}</ol>}
        {user && NOTE_ROLES.includes(user.role) && data.status !== "CLOSED" && (
          <form className="stack" onSubmit={(event: FormEvent) => { event.preventDefault(); if (note.trim().length >= 5 && !saveNote.isPending) saveNote.mutate(); }}>
            <label htmlFor="case-note">Tambah catatan<textarea id="case-note" rows={3} maxLength={500} value={note} onChange={(event) => setNote(event.target.value)} placeholder="Tulis temuan atau informasi yang ditemukan saat memeriksa…" /></label>
            {saveNote.error && <p className="error" role="alert">{errorMessage(saveNote.error)}</p>}
            <button type="submit" disabled={note.trim().length < 5 || saveNote.isPending}>{saveNote.isPending ? "Menyimpan…" : "Simpan catatan"}</button>
          </form>
        )}
      </section>
      <NarrativePanel caseId={id} caseClosed={data.status === "CLOSED"} />
      <section className="card" aria-labelledby="case-report-heading">
        <div className="section-head"><div><h2 id="case-report-heading">Draf laporan regulator</h2><p className="muted">Disusun otomatis dari data berkas ini dengan templat tetap. Perlu ditinjau pejabat berwenang sebelum dipakai.</p></div>{!showDraft && <button type="button" onClick={() => setShowDraft(true)}>Tampilkan draf</button>}</div>
        {showDraft && draft.isLoading && <p role="status">Menyusun draf…</p>}
        {showDraft && !!draft.error && <p className="error" role="alert">{errorMessage(draft.error)}</p>}
        {draft.data && <>
          {!draft.data.ready_for_review && <p className="notice"><Icon name="info" size={18} />Keputusan pelaporan belum disetujui; draf ini bersifat sementara.</p>}
          <pre className="mono" style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{draft.data.text}</pre>
          <div className="review-case-action">
            <button type="button" className="button-secondary" onClick={() => void navigator.clipboard?.writeText(draft.data!.text)}>Salin teks</button>{" "}
            <a className="btn-link secondary" download={`${draft.data.case_number}-draf-laporan.txt`} href={`data:text/plain;charset=utf-8,${encodeURIComponent(draft.data.text)}`}>Unduh .txt</a>
          </div>
        </>}
      </section>
      <section className="card" aria-labelledby="case-findings-heading">
        <div className="section-head"><div><h2 id="case-findings-heading">Temuan dalam pemeriksaan ini</h2><p className="muted">Buka temuan untuk membaca alasan penandaan, transaksi dan catatan peninjau.</p></div><span className="review-count">{data.alerts.length.toLocaleString("id-ID")} temuan</span></div>
        {data.alerts.length === 0 ? <div className="empty-state"><Icon name="file" size={28} /><h3>Belum ada temuan terkait</h3><p>Temuan yang ditautkan akan tampil di bagian ini.</p></div> : (
          <ol className="review-finding-list">{data.alerts.map((alert) => <li key={alert.id}><article className="review-finding">
            <div className="review-finding-icon"><Icon name="eye" size={21} /></div>
            <div className="review-finding-main"><div className="review-finding-meta"><Link to={`/entities/${alert.customer_id}`}>{alert.customer_name}</Link><StatusBadge status={alert.status} /></div><Link className="review-finding-title" to={`/alerts/${alert.id}`}>{patternTitle(alert.pattern_code)}</Link><p>{patternSummary(alert.pattern_code)}</p><div className="review-finding-foot"><span>{alert.customer_ref}</span><span>Dibuat {formatDateTime(alert.created_at)}</span></div></div>
            <Link className="btn-link review-investigate" to={`/alerts/${alert.id}`} aria-label={`Buka temuan untuk ${alert.customer_name}`}>Buka temuan<Icon name="arrow-right" size={17} /></Link>
          </article></li>)}</ol>
        )}
        <SignalNotice text={SIGNAL_NOTICE} />
      </section>
      <details className="card review-technical"><summary><Icon name="layers" size={19} /><span>Identitas dan referensi pemeriksaan<small>Detail untuk penelusuran oleh petugas.</small></span></summary><div className="review-technical-body"><dl className="facts review-facts"><dt>ID pemeriksaan</dt><dd className="mono">{data.id}</dd><dt>ID petugas yang ditugaskan</dt><dd className="mono">{data.assigned_to ?? "Belum ditugaskan"}</dd><dt>Status asli</dt><dd className="mono">{data.status}</dd><dt>Waktu dibuat</dt><dd>{formatDateTime(data.created_at)}</dd><dt>ID rangkaian aktivitas</dt><dd className="mono">{data.correlation_id}</dd></dl><p className="review-caption muted">ID rangkaian aktivitas (correlation ID) membantu menemukan catatan yang berasal dari proses yang sama.</p></div></details>
    </>
  );
}


type Mut = { mutate: () => void; isPending: boolean; error: unknown };
interface ActionProps {
  data: CaseDetail; role: UserRole | undefined; userId: string | undefined;
  outcome: CaseOutcome; setOutcome: (v: CaseOutcome) => void; reason: string; setReason: (v: string) => void;
  rejectReason: string; setRejectReason: (v: string) => void;
  start: Mut; submit: Mut; approve: Mut; reject: Mut;
}

function CaseActions(p: ActionProps) {
  const { data, role } = p;
  const closure = parseReason(data.closed_reason);
  const outcomeLabel = OUTCOMES.find((item) => item.value === closure.outcome)?.label;
  const closureBlock = data.closed_reason && (
    <div className="review-recorded-reason"><span className="eyebrow">KEPUTUSAN YANG DIAJUKAN</span>{outcomeLabel && <p><strong>{outcomeLabel}</strong></p>}<p>{closure.text}</p></div>
  );
  if (data.status === "CLOSED") {
    return <><div className="review-recorded-decision" role="status"><Icon name="check" size={22} /><strong>Pemeriksaan ditutup{outcomeLabel ? `: ${outcomeLabel}` : ""}</strong></div>{closureBlock}
      <p className="muted review-caption">Penutupan disetujui oleh pihak kedua sesuai prinsip empat mata. Riwayat lengkap ada di riwayat aktivitas.</p></>;
  }
  if (data.status === "PENDING_CLOSURE") {
    const canCheck = !!role && CHECKER_ROLES.includes(role);
    const isMaker = data.closure_submitted_by === p.userId;
    const rejectShort = p.rejectReason.trim().length < 10;
    return <>{closureBlock}
      {!canCheck && <p className="muted">Menunggu persetujuan penanggung jawab pemeriksaan atau penanggung jawab kepatuhan.</p>}
      {canCheck && isMaker && <p className="notice">Anda yang mengajukan penutupan ini. Persetujuan harus dilakukan orang lain (prinsip empat mata).</p>}
      {canCheck && !isMaker && <div className="stack">
        <button type="button" onClick={() => p.approve.mutate()} disabled={p.approve.isPending}>{p.approve.isPending ? "Menyetujui…" : "Setujui penutupan"}</button>
        <label htmlFor="reject-reason">Atau kembalikan untuk diperiksa lagi (alasan wajib)<textarea id="reject-reason" rows={3} value={p.rejectReason} onChange={(event) => p.setRejectReason(event.target.value)} /></label>
        <button type="button" className="button-secondary" onClick={() => p.reject.mutate()} disabled={rejectShort || p.reject.isPending}>{p.reject.isPending ? "Mengembalikan…" : "Kembalikan pemeriksaan"}</button>
        {!!(p.approve.error || p.reject.error) && <p className="error" role="alert">{errorMessage(p.approve.error ?? p.reject.error)}</p>}
      </div>}</>;
  }
  if (data.status === "OPEN" || data.status === "IN_PROGRESS") {
    const canStart = data.status === "OPEN" && !!role && START_ROLES.includes(role);
    const canSubmit = !!role && MAKER_ROLES.includes(role);
    const textShort = p.reason.trim().length < MIN_TEXT;
    return <>
      {canStart && <div className="stack"><p className="muted">Mulai pemeriksaan untuk menandai berkas ini sedang ditangani.</p><button type="button" onClick={() => p.start.mutate()} disabled={p.start.isPending}>{p.start.isPending ? "Memulai…" : "Mulai pemeriksaan"}</button>{!!p.start.error && <p className="error" role="alert">{errorMessage(p.start.error)}</p>}</div>}
      {canSubmit ? <form className="stack" onSubmit={(event: FormEvent) => { event.preventDefault(); if (!textShort && !p.submit.isPending) p.submit.mutate(); }}>
        <p className="muted review-caption">Setelah memeriksa temuan dan catatan, ajukan keputusan. Penutupan baru berlaku setelah disetujui orang lain.</p>
        <fieldset className="review-decisions" disabled={p.submit.isPending}><legend>Hasil pemeriksaan</legend>
          {OUTCOMES.map((item) => <label key={item.value} className={`review-choice ${p.outcome === item.value ? "review-choice-selected" : ""}`}><input type="radio" name="outcome" value={item.value} checked={p.outcome === item.value} onChange={() => p.setOutcome(item.value)} /><span><strong>{item.label}</strong><small>{item.help}</small></span></label>)}
        </fieldset>
        <label htmlFor="closure-reason">Dasar keputusan<textarea id="closure-reason" rows={4} value={p.reason} onChange={(event) => p.setReason(event.target.value)} placeholder="Jelaskan temuan pemeriksaan dan alasan keputusan…" /></label>
        <div className="review-reason-guidance"><span>Minimal {MIN_TEXT} karakter.</span><span className={textShort ? "muted" : "ok"} aria-live="polite">{p.reason.trim().length}/{MIN_TEXT}</span></div>
        {!!p.submit.error && <p className="error" role="alert">{errorMessage(p.submit.error)}</p>}
        <button type="submit" disabled={textShort || p.submit.isPending}>{p.submit.isPending ? "Mengajukan…" : "Ajukan penutupan"}</button>
      </form> : !canStart && <p className="muted">Keputusan pemeriksaan diajukan oleh petugas pemeriksaan.</p>}
    </>;
  }
  return <p className="muted">Berkas ini berstatus {data.status}; belum ada tindakan yang tersedia di layar ini.</p>;
}
