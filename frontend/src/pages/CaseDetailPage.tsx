import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";

import {
  addNote,
  approveClosure,
  fetchCase,
  fetchEvidence,
  fetchReportDraft,
  rejectClosure,
  startCase,
  submitClosure,
  uploadEvidenceFile,
} from "../api/cases";
import { errorMessage } from "../api/errors";
import { fetchScreeningResults } from "../api/screening";
import { composeReason, type CaseOutcome, OUTCOMES, parseReason } from "../caseOutcome";
import { GraphPanel } from "../components/GraphPanel";
import { Icon, type IconName } from "../components/Icon";
import { NarrativePanel } from "../components/NarrativePanel";
import { SignalNotice, SIGNAL_NOTICE } from "../components/Notices";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import { patternSummary, patternTitle } from "../explanations";
import { formatDateTime } from "../format";
import type { CaseDetail, CaseStatus, EvidenceItem, UserRole } from "../types";
import type { ScreeningSummary } from "../types/investigate";
import { ScreeningBadge } from "./ScreeningPages";
import "../review.css";
import "../investigate.css";

const CASE_HELP: Record<CaseStatus, string> = {
  OPEN: "Berkas pemeriksaan telah dibuat. Mulai pemeriksaan, telaah temuan serta daftar pantau subjek, lalu kumpulkan catatan dan bukti.",
  IN_PROGRESS: "Pemeriksaan sedang berlangsung. Lengkapi catatan atau bukti, tinjau narasi pemeriksaan bila perlu, lalu ajukan keputusan.",
  PENDING_CLOSURE: "Penutupan telah diajukan dan menunggu persetujuan pihak kedua sesuai prinsip empat mata.",
  CLOSED: "Pemeriksaan sudah ditutup. Keputusan, catatan, narasi yang disetujui, dan draf laporan tetap tersimpan untuk ditelusuri.",
  REOPENED: "Berkas pemeriksaan telah dibuka kembali untuk ditindaklanjuti.",
  ESCALATED: "Pemeriksaan telah diteruskan untuk penanganan berikutnya.",
  REFERRED: "Pemeriksaan telah dirujuk untuk penanganan berikutnya.",
};

const MIN_TEXT = 20;
const MIN_REJECT = 10;
const MAX_EVIDENCE_BYTES = 10 * 1024 * 1024;
const START_ROLES: UserRole[] = ["ROLE_INVESTIGATOR", "ROLE_SENIOR_INVESTIGATOR", "ROLE_MLRO"];
const MAKER_ROLES: UserRole[] = ["ROLE_INVESTIGATOR", "ROLE_SENIOR_INVESTIGATOR"];
const CHECKER_ROLES: UserRole[] = ["ROLE_SENIOR_INVESTIGATOR", "ROLE_MLRO"];
const NOTE_ROLES: UserRole[] = ["ROLE_INVESTIGATOR", "ROLE_SENIOR_INVESTIGATOR", "ROLE_MLRO", "ROLE_TRIAGE", "ROLE_ADMIN"];
const OPEN_SCREENING_STATES = new Set(["POTENTIAL_MATCH", "UNDER_REVIEW", "POSSIBLE_MATCH"]);

function evidenceLabel(item: EvidenceItem): string {
  if (item.evidence_type === "NOTE") return "Catatan";
  if (item.evidence_type === "SCREENSHOT") return "Tangkapan layar";
  if (item.evidence_type === "DOCUMENT") return "Dokumen";
  if (item.evidence_type === "EXTERNAL_LINK") return "Tautan";
  if (item.file_name.startsWith("graph-")) return "Tangkapan graf";
  return "Bukti lain";
}

function evidenceIcon(item: EvidenceItem): IconName {
  if (item.evidence_type === "SCREENSHOT") return "eye";
  if (item.evidence_type === "OTHER" && item.file_name.startsWith("graph-")) return "layers";
  return "file";
}

function formatBytes(bytes: number | null): string | null {
  if (bytes === null || bytes < 0) return null;
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function caseStepIndex(status: CaseStatus): number {
  if (status === "OPEN") return 0;
  if (status === "IN_PROGRESS" || status === "REOPENED") return 1;
  if (status === "PENDING_CLOSURE") return 2;
  if (status === "CLOSED") return 4;
  return 1;
}

export function CaseDetailPage() {
  const { id = "" } = useParams();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["case", id],
    queryFn: () => fetchCase(id),
    enabled: id !== "",
  });
  const evidence = useQuery({
    queryKey: ["evidence", id],
    queryFn: () => fetchEvidence(id),
    enabled: id !== "",
  });

  const [outcome, setOutcome] = useState<CaseOutcome>("NOT_SUSPICIOUS");
  const [reason, setReason] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [evidenceMode, setEvidenceMode] = useState<"note" | "file">("note");
  const [note, setNote] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadType, setUploadType] = useState<"DOCUMENT" | "SCREENSHOT" | "OTHER">("DOCUMENT");
  const [uploadDesc, setUploadDesc] = useState("");
  const [uploadSizeError, setUploadSizeError] = useState("");
  const [showGraph, setShowGraph] = useState(false);
  const [graphSubjectId, setGraphSubjectId] = useState<string>("");
  const [showDraft, setShowDraft] = useState(false);
  const [copied, setCopied] = useState(false);

  const draft = useQuery({
    queryKey: ["report-draft", id, data?.updated_at],
    queryFn: () => fetchReportDraft(id),
    enabled: showDraft && id !== "",
  });

  const subjects = useMemo(() => {
    const map = new Map<string, { id: string; ref: string; name: string; alertCount: number }>();
    for (const alert of data?.alerts ?? []) {
      const existing = map.get(alert.customer_id);
      if (existing) {
        existing.alertCount += 1;
      } else {
        map.set(alert.customer_id, {
          id: alert.customer_id,
          ref: alert.customer_ref,
          name: alert.customer_name,
          alertCount: 1,
        });
      }
    }
    return [...map.values()];
  }, [data?.alerts]);

  const canCheckScreening = !!user && user.role !== "ROLE_MANAGEMENT";
  const screeningQueries = useQueries({
    queries: subjects.map((subject) => ({
      queryKey: ["screening-results", "customer", subject.id],
      queryFn: () => fetchScreeningResults({ customer_id: subject.id }),
      enabled: canCheckScreening && subjects.length > 0,
      retry: false,
    })),
  });

  const screeningBySubject = useMemo(() => {
    const out = new Map<string, ScreeningSummary[]>();
    subjects.forEach((subject, idx) => {
      out.set(subject.id, screeningQueries[idx]?.data?.items ?? []);
    });
    return out;
  }, [subjects, screeningQueries]);

  const unresolvedScreening = useMemo(() => {
    const open: ScreeningSummary[] = [];
    for (const items of screeningBySubject.values()) {
      for (const item of items) {
        if (OPEN_SCREENING_STATES.has(item.state)) open.push(item);
      }
    }
    return open;
  }, [screeningBySubject]);

  function refreshAfter(updated: CaseDetail) {
    queryClient.setQueryData(["case", id], updated);
    for (const key of ["cases", "audit", "overview", "report-draft", "entity"]) {
      void queryClient.invalidateQueries({ queryKey: [key] });
    }
  }
  function refreshEvidence() {
    for (const key of ["evidence", "audit", "report-draft", "screening-result"]) {
      void queryClient.invalidateQueries({ queryKey: [key] });
    }
  }

  const start = useMutation({ mutationFn: () => startCase(id), onSuccess: refreshAfter });
  const submit = useMutation({
    mutationFn: () => submitClosure(id, composeReason(outcome, reason)),
    onSuccess: (updated) => {
      refreshAfter(updated);
      setReason("");
    },
  });
  const approve = useMutation({ mutationFn: () => approveClosure(id), onSuccess: refreshAfter });
  const reject = useMutation({
    mutationFn: () => rejectClosure(id, rejectReason.trim()),
    onSuccess: (updated) => {
      refreshAfter(updated);
      setRejectReason("");
    },
  });
  const saveNote = useMutation({
    mutationFn: () => addNote(id, note.trim()),
    onSuccess: () => {
      setNote("");
      refreshEvidence();
    },
  });
  const saveFile = useMutation({
    mutationFn: () => uploadEvidenceFile(id, uploadFile as File, uploadType, uploadDesc),
    onSuccess: () => {
      setUploadFile(null);
      setUploadDesc("");
      setUploadSizeError("");
      if (fileRef.current) fileRef.current.value = "";
      refreshEvidence();
    },
  });

  if (isLoading) {
    return (
      <div className="card empty-state" role="status">
        <Icon name="clock" size={28} />
        <h2>Menyiapkan berkas pemeriksaan…</h2>
        <p>Mengambil ringkasan dan temuan yang terkait.</p>
      </div>
    );
  }
  if (error || !data) {
    return (
      <div className="card review-load-error" role="alert">
        <h1>Pemeriksaan belum dapat dimuat</h1>
        <p>{errorMessage(error)}</p>
        <button type="button" className="button-secondary" onClick={() => void refetch()}>Coba lagi</button>
        <Link to="/cases">Kembali ke daftar pemeriksaan</Link>
      </div>
    );
  }

  const stepIndex = caseStepIndex(data.status);
  const activeGraphSubject = subjects.find((s) => s.id === graphSubjectId) ?? subjects[0];
  const canEditEvidence = !!user && NOTE_ROLES.includes(user.role) && data.status !== "CLOSED";
  const steps = [
    { num: 1, title: "Berkas dibuka", hint: "Dari temuan diteruskan" },
    { num: 2, title: "Pemeriksaan & bukti", hint: "Entity 360, screening, graf, catatan" },
    { num: 3, title: "Persetujuan empat mata", hint: "Tinjauan pihak kedua" },
    { num: 4, title: "Keputusan & draf laporan", hint: "Tercatat pada jejak audit" },
  ];

  async function copyDraftText(text: string) {
    try {
      await navigator.clipboard?.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  return (
    <>
      <Link className="btn-link secondary review-back" to="/cases">
        <Icon name="arrow-left" size={16} />Kembali ke daftar pemeriksaan
      </Link>
      <div className="page-header">
        <div>
          <p className="eyebrow">PEMERIKSAAN LANJUTAN</p>
          <h1>{data.case_number}</h1>
          <p className="page-subtitle">
            Satu berkas lengkap untuk menelaah temuan, profil subjek, bukti, narasi, keputusan empat mata, dan draf laporan.
          </p>
        </div>
        <StatusBadge status={data.status} kind="case" />
      </div>

      <ol className="case-progress" aria-label="Tahapan penanganan pemeriksaan">
        {steps.map((step, idx) => {
          const isDone = stepIndex > idx;
          const isCurrent = stepIndex === idx;
          return (
            <li
              key={step.num}
              className={`case-step ${isDone ? "is-done" : isCurrent ? "is-current" : ""}`}
              aria-current={isCurrent ? "step" : undefined}
            >
              <span className="case-step-num" aria-hidden="true">
                {isDone ? <Icon name="check" size={14} /> : step.num}
              </span>
              <div>
                <strong>{step.title}</strong>
                <small>{step.hint}</small>
              </div>
            </li>
          );
        })}
      </ol>

      <div className="review-case-overview">
        <section className="card review-case-story">
          <span className="review-story-icon"><Icon name="file" size={27} /></span>
          <div>
            <h2>Posisi pemeriksaan saat ini</h2>
            <p>{CASE_HELP[data.status]}</p>
            <dl className="review-case-meta">
              <div><dt>Dibuka oleh</dt><dd>{data.opened_by_email}</dd></div>
              <div><dt>Penugasan</dt><dd>{data.assigned_to_email ?? "Belum ditugaskan"}</dd></div>
              <div><dt>Terakhir diperbarui</dt><dd>{formatDateTime(data.updated_at)}</dd></div>
            </dl>
          </div>
        </section>
        <section className="card review-case-history">
          <Icon name="history" size={24} />
          <h2>Ikuti jejak penanganan</h2>
          <p>Riwayat aktivitas mencatat perubahan status dan tindakan agar keputusan dapat ditelusuri.</p>
          <Link className="btn-link secondary" to={`/audit?correlation_id=${data.correlation_id}`}>
            Buka riwayat pemeriksaan<Icon name="arrow-right" size={16} />
          </Link>
        </section>
      </div>

      {subjects.length > 0 && (
        <section className="card" aria-labelledby="case-subjects-heading">
          <div className="section-head">
            <div>
              <h2 id="case-subjects-heading">Subjek, Entity 360 & status daftar pantau</h2>
              <p className="muted">
                Periksa profil pelanggan, status daftar pantau (wajib selesai sebelum penutupan sesuai FR-805), serta relasi antar pihak.
              </p>
            </div>
            <div className="inline-controls">
              <button
                type="button"
                className="button-secondary"
                onClick={() => setShowGraph((value) => !value)}
              >
                <Icon name="layers" size={16} />
                {showGraph ? "Sembunyikan graf relasi" : "Tampilkan graf relasi"}
              </button>
            </div>
          </div>

          <div className="case-subject-grid">
            {subjects.map((subject) => {
              const matches = screeningBySubject.get(subject.id) ?? [];
              const openCount = matches.filter((m) => OPEN_SCREENING_STATES.has(m.state)).length;
              return (
                <article key={subject.id} className="case-subject-card">
                  <div className="case-subject-head">
                    <div>
                      <h3>{subject.name}</h3>
                      <span className="muted small mono">{subject.ref}</span>
                      <span className="muted small"> · {subject.alertCount} temuan dalam berkas ini</span>
                    </div>
                    <Link className="btn-link secondary" to={`/entities/${subject.id}`}>
                      Buka Entity 360<Icon name="arrow-right" size={14} />
                    </Link>
                  </div>
                  {canCheckScreening && (
                    <div className="case-subject-screening">
                      <span className="muted small">
                        <strong>Daftar pantau:</strong>{" "}
                        {matches.length === 0
                          ? "Tidak ada potential match tercatat"
                          : openCount > 0
                            ? `${openCount} hasil belum selesai ditinjau`
                            : `${matches.length} hasil sudah diselesaikan`}
                      </span>
                      {matches.map((m) => (
                        <div key={m.id} className="case-subject-match">
                          <span>
                            {m.list_primary_name}{" "}
                            <span className="muted small mono">({m.list_record_id} · {Number(m.combined_score).toFixed(3)})</span>
                          </span>
                          <ScreeningBadge state={m.state} />
                          <Link to={`/screening/${m.id}`}>Tinjau</Link>
                        </div>
                      ))}
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        </section>
      )}

      {showGraph && activeGraphSubject && (
        <>
          {subjects.length > 1 && (
            <div className="sc-tabs" role="group" aria-label="Pilih subjek graf">
              {subjects.map((subject) => (
                <button
                  key={subject.id}
                  type="button"
                  className={activeGraphSubject.id === subject.id ? "" : "button-secondary"}
                  onClick={() => setGraphSubjectId(subject.id)}
                >
                  {subject.name} ({subject.ref})
                </button>
              ))}
            </div>
          )}
          <GraphPanel
            customerId={activeGraphSubject.id}
            cases={[{ id: data.id, case_number: data.case_number, status: data.status }]}
            defaultCaseId={data.id}
            heading={`Relasi antar pihak · ${activeGraphSubject.name}`}
          />
        </>
      )}

      <section className="card review-decision-card" aria-labelledby="case-action-heading">
        <span className="review-step-label">TINDAK LANJUT PEMERIKSAAN</span>
        <h2 id="case-action-heading">Putuskan hasil pemeriksaan</h2>
        <CaseActions
          data={data}
          role={user?.role}
          userId={user?.id}
          outcome={outcome}
          setOutcome={setOutcome}
          reason={reason}
          setReason={setReason}
          rejectReason={rejectReason}
          setRejectReason={setRejectReason}
          unresolvedScreening={unresolvedScreening}
          start={start}
          submit={submit}
          approve={approve}
          reject={reject}
        />
      </section>

      <section className="card" aria-labelledby="case-evidence-heading">
        <div className="section-head">
          <div>
            <h2 id="case-evidence-heading">Catatan dan bukti pemeriksaan</h2>
            <p className="muted">Catatan dan berkas bukti bersifat tambah-saja: tidak dapat diubah atau dihapus setelah disimpan.</p>
          </div>
          <span className="review-count">{(evidence.data?.total ?? 0).toLocaleString("id-ID")} item</span>
        </div>

        {evidence.isError && <p className="error" role="alert">{errorMessage(evidence.error)}</p>}
        {evidence.data && evidence.data.items.length === 0 && (
          <div className="empty-state">
            <Icon name="file" size={28} />
            <h3>Belum ada catatan atau bukti</h3>
            <p>Tambahkan temuan pemeriksaan atau unggah dokumen pendukung agar keputusan dan narasi dapat ditelusuri.</p>
          </div>
        )}
        {evidence.data && evidence.data.items.length > 0 && (
          <ol className="review-finding-list">
            {evidence.data.items.map((item) => {
              const sizeText = formatBytes(item.file_size_bytes);
              return (
                <li key={item.id}>
                  <article className="review-finding review-finding-evidence">
                    <div className="review-finding-icon">
                      <Icon name={evidenceIcon(item)} size={21} />
                    </div>
                    <div className="review-finding-main">
                      <div className="review-finding-meta">
                        <span>{item.uploaded_by_email}</span>
                        <span>{formatDateTime(item.created_at)}</span>
                      </div>
                      <p>{item.description ?? item.file_name}</p>
                      <div className="review-finding-foot">
                        {item.evidence_type !== "NOTE" && <span className="mono">{item.file_name}</span>}
                        {sizeText && <span>{sizeText}</span>}
                        {item.file_hash && <span className="mono">SHA-256 {item.file_hash.slice(0, 16)}…</span>}
                      </div>
                    </div>
                    <span className="badge review-finding-badge">{evidenceLabel(item)}</span>
                  </article>
                </li>
              );
            })}
          </ol>
        )}

        {canEditEvidence && (
          <div className="evidence-form-wrap">
            <div className="sc-tabs" role="group" aria-label="Jenis masukan bukti">
              <button
                type="button"
                className={evidenceMode === "note" ? "" : "button-secondary"}
                aria-pressed={evidenceMode === "note"}
                onClick={() => setEvidenceMode("note")}
              >
                Tambah catatan
              </button>
              <button
                type="button"
                className={evidenceMode === "file" ? "" : "button-secondary"}
                aria-pressed={evidenceMode === "file"}
                onClick={() => setEvidenceMode("file")}
              >
                Unggah berkas bukti
              </button>
            </div>

            {evidenceMode === "note" ? (
              <form
                className="stack"
                onSubmit={(event: FormEvent) => {
                  event.preventDefault();
                  if (note.trim().length >= 5 && !saveNote.isPending) saveNote.mutate();
                }}
              >
                <label htmlFor="case-note">
                  Catatan pemeriksa
                  <textarea
                    id="case-note"
                    rows={3}
                    maxLength={500}
                    value={note}
                    onChange={(event) => setNote(event.target.value)}
                    placeholder="Tulis temuan atau informasi yang ditemukan saat memeriksa…"
                  />
                </label>
                {saveNote.error && <p className="error" role="alert">{errorMessage(saveNote.error)}</p>}
                <button type="submit" disabled={note.trim().length < 5 || saveNote.isPending}>
                  {saveNote.isPending ? "Menyimpan…" : "Simpan catatan"}
                </button>
              </form>
            ) : (
              <form
                className="stack"
                onSubmit={(event: FormEvent) => {
                  event.preventDefault();
                  if (uploadFile && !uploadSizeError && !saveFile.isPending) saveFile.mutate();
                }}
              >
                <label htmlFor="case-evidence-type">
                  Jenis bukti
                  <select
                    id="case-evidence-type"
                    value={uploadType}
                    onChange={(event) => setUploadType(event.target.value as "DOCUMENT" | "SCREENSHOT" | "OTHER")}
                  >
                    <option value="DOCUMENT">Dokumen</option>
                    <option value="SCREENSHOT">Tangkapan layar</option>
                    <option value="OTHER">Bukti lain</option>
                  </select>
                </label>
                <label htmlFor="case-evidence-file">
                  Pilih berkas sintetis (maksimal 10 MB)
                  <input
                    id="case-evidence-file"
                    ref={fileRef}
                    type="file"
                    onChange={(event) => {
                      const file = event.target.files?.[0] ?? null;
                      if (file && file.size > MAX_EVIDENCE_BYTES) {
                        setUploadFile(null);
                        setUploadSizeError("Ukuran berkas melebihi batas 10 MB.");
                      } else {
                        setUploadFile(file);
                        setUploadSizeError("");
                      }
                    }}
                  />
                </label>
                <label htmlFor="case-evidence-desc">
                  Keterangan bukti
                  <input
                    id="case-evidence-desc"
                    maxLength={500}
                    value={uploadDesc}
                    onChange={(event) => setUploadDesc(event.target.value)}
                    placeholder="Contoh: Mutasi rekening sintetis periode 1–7 Oktober"
                  />
                </label>
                {uploadSizeError && <p className="error" role="alert">{uploadSizeError}</p>}
                {saveFile.error && <p className="error" role="alert">{errorMessage(saveFile.error)}</p>}
                <button type="submit" disabled={!uploadFile || !!uploadSizeError || saveFile.isPending}>
                  {saveFile.isPending ? "Mengunggah…" : "Simpan berkas bukti"}
                </button>
              </form>
            )}
          </div>
        )}
      </section>

      <NarrativePanel caseId={id} caseClosed={data.status === "CLOSED"} />

      <section className="card" aria-labelledby="case-report-heading">
        <div className="section-head">
          <div>
            <h2 id="case-report-heading">Draf laporan regulator</h2>
            <p className="muted">
              Disusun otomatis dari data berkas ini dengan templat tetap. Dokumen internal untuk ditinjau pejabat berwenang,
              bukan pengiriman langsung ke regulator.
            </p>
          </div>
          <div className="inline-controls">
            {draft.data && (
              <span className={`badge ${draft.data.ready_for_review ? "badge-green" : "badge-amber"}`}>
                {draft.data.ready_for_review ? "Siap ditinjau pejabat berwenang" : "Draf sementara"}
              </span>
            )}
            <button
              type="button"
              className={showDraft ? "button-secondary" : ""}
              onClick={() => setShowDraft((value) => !value)}
            >
              {showDraft ? "Sembunyikan draf" : "Tampilkan draf"}
            </button>
          </div>
        </div>
        {showDraft && draft.isLoading && <p role="status">Menyusun draf…</p>}
        {showDraft && !!draft.error && <p className="error" role="alert">{errorMessage(draft.error)}</p>}
        {showDraft && draft.data && (
          <>
            {!draft.data.ready_for_review && (
              <p className="notice">
                <Icon name="info" size={18} />
                Keputusan “Layak dilaporkan ke regulator” belum disetujui pada tahap empat mata; draf ini bersifat sementara.
              </p>
            )}
            <pre className="mono report-preview">{draft.data.text}</pre>
            <div className="nv-actions">
              <button
                type="button"
                className="button-secondary"
                onClick={() => void copyDraftText(draft.data!.text)}
              >
                {copied ? "Tersalin ke papan klip" : "Salin teks"}
              </button>
              <a
                className="btn-link secondary"
                download={`${draft.data.case_number}-draf-laporan.txt`}
                href={`data:text/plain;charset=utf-8,${encodeURIComponent(draft.data.text)}`}
              >
                Unduh .txt
              </a>
              <button
                type="button"
                className="button-secondary"
                disabled={draft.isFetching}
                onClick={() => void draft.refetch()}
              >
                {draft.isFetching ? "Memperbarui…" : "Perbarui draf"}
              </button>
            </div>
          </>
        )}
      </section>

      <section className="card" aria-labelledby="case-findings-heading">
        <div className="section-head">
          <div>
            <h2 id="case-findings-heading">Temuan dalam pemeriksaan ini</h2>
            <p className="muted">Buka temuan untuk membaca alasan penandaan, transaksi, dan catatan peninjau.</p>
          </div>
          <span className="review-count">{data.alerts.length.toLocaleString("id-ID")} temuan</span>
        </div>
        {data.alerts.length === 0 ? (
          <div className="empty-state">
            <Icon name="file" size={28} />
            <h3>Belum ada temuan terkait</h3>
            <p>Temuan yang ditautkan akan tampil di bagian ini.</p>
          </div>
        ) : (
          <ol className="review-finding-list">
            {data.alerts.map((alert) => (
              <li key={alert.id}>
                <article className="review-finding">
                  <div className="review-finding-icon">
                    <Icon name={alert.pattern_code === "ML_SCORE" ? "activity" : "eye"} size={21} />
                  </div>
                  <div className="review-finding-main">
                    <div className="review-finding-meta">
                      <Link to={`/entities/${alert.customer_id}`}>{alert.customer_name}</Link>
                      <StatusBadge status={alert.status} />
                    </div>
                    <Link className="review-finding-title" to={`/alerts/${alert.id}`}>
                      {patternTitle(alert.pattern_code)}
                    </Link>
                    <p>{patternSummary(alert.pattern_code)}</p>
                    <div className="review-finding-foot">
                      <span>{alert.customer_ref}</span>
                      <span>Dibuat {formatDateTime(alert.created_at)}</span>
                    </div>
                  </div>
                  <Link
                    className="btn-link review-investigate"
                    to={`/alerts/${alert.id}`}
                    aria-label={`Buka temuan untuk ${alert.customer_name}`}
                  >
                    Buka temuan<Icon name="arrow-right" size={17} />
                  </Link>
                </article>
              </li>
            ))}
          </ol>
        )}
        <SignalNotice text={SIGNAL_NOTICE} />
      </section>

      <details className="card review-technical">
        <summary>
          <Icon name="layers" size={19} />
          <span>
            Identitas dan referensi pemeriksaan
            <small>Detail untuk penelusuran oleh petugas.</small>
          </span>
        </summary>
        <div className="review-technical-body">
          <dl className="facts review-facts">
            <dt>ID pemeriksaan</dt><dd className="mono">{data.id}</dd>
            <dt>Petugas yang ditugaskan</dt><dd>{data.assigned_to_email ?? "Belum ditugaskan"}</dd>
            <dt>Status asli</dt><dd className="mono">{data.status}</dd>
            <dt>Waktu dibuat</dt><dd>{formatDateTime(data.created_at)}</dd>
            <dt>ID rangkaian aktivitas</dt><dd className="mono">{data.correlation_id}</dd>
          </dl>
          <p className="review-caption muted">
            ID rangkaian aktivitas (correlation ID) membantu menemukan catatan yang berasal dari proses yang sama.
          </p>
        </div>
      </details>
    </>
  );
}

type Mut = { mutate: () => void; isPending: boolean; error: unknown };
interface ActionProps {
  data: CaseDetail;
  role: UserRole | undefined;
  userId: string | undefined;
  outcome: CaseOutcome;
  setOutcome: (v: CaseOutcome) => void;
  reason: string;
  setReason: (v: string) => void;
  rejectReason: string;
  setRejectReason: (v: string) => void;
  unresolvedScreening: ScreeningSummary[];
  start: Mut;
  submit: Mut;
  approve: Mut;
  reject: Mut;
}

function CaseActions(p: ActionProps) {
  const { data, role } = p;
  const closure = parseReason(data.closed_reason);
  const outcomeLabel = OUTCOMES.find((item) => item.value === closure.outcome)?.label;
  const closureBlock = data.closed_reason && (
    <div className="review-recorded-reason">
      <span className="eyebrow">KEPUTUSAN YANG DIAJUKAN</span>
      {outcomeLabel && <p><strong>{outcomeLabel}</strong></p>}
      <p>{closure.text}</p>
    </div>
  );

  if (data.status === "CLOSED") {
    return (
      <>
        <div className="review-recorded-decision" role="status">
          <Icon name="check" size={22} />
          <strong>Pemeriksaan ditutup{outcomeLabel ? `: ${outcomeLabel}` : ""}</strong>
        </div>
        {closureBlock}
        {(data.closure_submitted_by_email || data.closure_approved_by_email) && (
          <dl className="facts review-facts">
            {data.closure_submitted_by_email && (
              <>
                <dt>Diajukan oleh (maker)</dt>
                <dd>{data.closure_submitted_by_email}</dd>
              </>
            )}
            {data.closure_approved_by_email && (
              <>
                <dt>Disetujui oleh (checker)</dt>
                <dd>{data.closure_approved_by_email}</dd>
              </>
            )}
          </dl>
        )}
        <p className="muted review-caption">
          Penutupan disetujui oleh pihak kedua sesuai prinsip empat mata. Riwayat lengkap ada di riwayat aktivitas.
        </p>
      </>
    );
  }

  if (data.status === "PENDING_CLOSURE") {
    const canCheck = !!role && CHECKER_ROLES.includes(role);
    const isMaker = data.closure_submitted_by === p.userId;
    const rejectShort = p.rejectReason.trim().length < MIN_REJECT;
    return (
      <>
        {closureBlock}
        {data.closure_submitted_by_email && (
          <p className="muted review-caption">Diajukan oleh: <strong>{data.closure_submitted_by_email}</strong></p>
        )}
        {!canCheck && (
          <p className="muted review-caption">
            Menunggu persetujuan Penanggung jawab pemeriksaan atau Penanggung jawab kepatuhan (MLRO).
          </p>
        )}
        {canCheck && isMaker && (
          <p className="notice" style={{ marginTop: "var(--space-4)" }}>
            <Icon name="info" size={18} />
            Anda yang mengajukan penutupan ini. Persetujuan harus dilakukan orang lain (prinsip empat mata).
          </p>
        )}
        {canCheck && !isMaker && (
          <div className="stack case-action-divider">
            <div className="case-action-row">
              <button type="button" onClick={() => p.approve.mutate()} disabled={p.approve.isPending}>
                <Icon name="check" size={16} />
                {p.approve.isPending ? "Menyetujui…" : "Setujui penutupan"}
              </button>
            </div>
            <label htmlFor="reject-reason">
              Atau kembalikan untuk diperiksa lagi (alasan wajib)
              <textarea
                id="reject-reason"
                rows={3}
                value={p.rejectReason}
                onChange={(event) => p.setRejectReason(event.target.value)}
                placeholder="Jelaskan hal yang perlu dilengkapi atau ditinjau ulang oleh pemeriksa…"
              />
            </label>
            <div className="review-reason-guidance">
              <span>Minimal {MIN_REJECT} karakter.</span>
              <span className={rejectShort ? "muted" : "ok"} aria-live="polite">
                {p.rejectReason.trim().length}/{MIN_REJECT}
              </span>
            </div>
            <button
              type="button"
              className="button-secondary"
              onClick={() => p.reject.mutate()}
              disabled={rejectShort || p.reject.isPending}
            >
              {p.reject.isPending ? "Mengembalikan…" : "Kembalikan pemeriksaan"}
            </button>
            {!!(p.approve.error || p.reject.error) && (
              <p className="error" role="alert">{errorMessage(p.approve.error ?? p.reject.error)}</p>
            )}
          </div>
        )}
      </>
    );
  }

  if (data.status === "OPEN" || data.status === "IN_PROGRESS") {
    const canStart = data.status === "OPEN" && !!role && START_ROLES.includes(role);
    const canSubmit = !!role && MAKER_ROLES.includes(role);
    const textShort = p.reason.trim().length < MIN_TEXT;
    return (
      <>
        {canStart && (
          <div className="stack">
            <p className="muted">Mulai pemeriksaan untuk menandai berkas ini sedang ditangani.</p>
            <button type="button" onClick={() => p.start.mutate()} disabled={p.start.isPending}>
              {p.start.isPending ? "Memulai…" : "Mulai pemeriksaan"}
            </button>
            {!!p.start.error && <p className="error" role="alert">{errorMessage(p.start.error)}</p>}
          </div>
        )}

        {p.unresolvedScreening.length > 0 && canSubmit && (
          <div className="graph-banner" role="status" style={{ marginTop: canStart ? "var(--space-4)" : 0 }}>
            <Icon name="alert" size={16} />
            <div>
              <strong>Prasyarat penutupan belum terpenuhi (FR-805):</strong> masih ada{" "}
              {p.unresolvedScreening.length} hasil daftar pantau pada subjek yang belum diselesaikan (
              {p.unresolvedScreening.map((item, index) => (
                <span key={item.id}>
                  {index > 0 && ", "}
                  <Link to={`/screening/${item.id}`}>{item.party.full_name} · {item.list_record_id}</Link>
                </span>
              ))}
              ). Selesaikan terlebih dahulu sebelum mengajukan penutupan.
            </div>
          </div>
        )}

        {canSubmit ? (
          <form
            className={`stack ${canStart ? "case-action-divider" : ""}`}
            onSubmit={(event: FormEvent) => {
              event.preventDefault();
              if (!textShort && !p.submit.isPending) p.submit.mutate();
            }}
          >
            <p className="muted review-caption">
              Setelah memeriksa temuan, daftar pantau, dan catatan/bukti, ajukan keputusan. Penutupan baru berlaku setelah
              disetujui orang lain (prinsip empat mata).
            </p>
            <fieldset className="review-decisions" disabled={p.submit.isPending}>
              <legend>Hasil pemeriksaan</legend>
              {OUTCOMES.map((item) => (
                <label
                  key={item.value}
                  className={`review-choice ${p.outcome === item.value ? "review-choice-selected" : ""}`}
                >
                  <input
                    type="radio"
                    name="outcome"
                    value={item.value}
                    checked={p.outcome === item.value}
                    onChange={() => p.setOutcome(item.value)}
                  />
                  <span>
                    <strong>{item.label}</strong>
                    <small>{item.help}</small>
                  </span>
                </label>
              ))}
            </fieldset>
            <label htmlFor="closure-reason">
              Dasar keputusan
              <textarea
                id="closure-reason"
                rows={4}
                value={p.reason}
                onChange={(event) => p.setReason(event.target.value)}
                placeholder="Jelaskan temuan pemeriksaan, bukti pendukung, dan alasan keputusan…"
              />
            </label>
            <div className="review-reason-guidance">
              <span>Minimal {MIN_TEXT} karakter.</span>
              <span className={textShort ? "muted" : "ok"} aria-live="polite">
                {p.reason.trim().length}/{MIN_TEXT}
              </span>
            </div>
            {!!p.submit.error && <p className="error" role="alert">{errorMessage(p.submit.error)}</p>}
            <button type="submit" disabled={textShort || p.submit.isPending}>
              {p.submit.isPending ? "Mengajukan…" : "Ajukan penutupan"}
            </button>
          </form>
        ) : (
          !canStart && <p className="muted">Keputusan pemeriksaan diajukan oleh petugas pemeriksaan (Investigator).</p>
        )}
      </>
    );
  }

  return <p className="muted">Berkas ini berstatus {data.status}; belum ada tindakan yang tersedia di layar ini.</p>;
}
