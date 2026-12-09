import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import { useEffect, useState } from "react";

import { errorMessage } from "../api/errors";
import {
  approveNarrative,
  editNarrative,
  fetchNarrative,
  fetchNarratives,
  fetchUsageLog,
  rejectNarrative,
  requestNarrative,
  resolveFlag,
} from "../api/narrative";
import { useAuth } from "../context/AuthContext";
import { formatDateTime } from "../format";
import type { UserRole } from "../types";
import type { NarrativeDetail, NarrativeSection, NarrativeState } from "../types/investigate";
import { Icon } from "./Icon";
import "../investigate.css";

const READ_ROLES: UserRole[] = ["ROLE_INVESTIGATOR", "ROLE_SENIOR_INVESTIGATOR", "ROLE_MLRO", "ROLE_AUDITOR"];
const WORK_ROLES: UserRole[] = ["ROLE_INVESTIGATOR", "ROLE_SENIOR_INVESTIGATOR", "ROLE_MLRO"];
const APPROVE_ROLES: UserRole[] = ["ROLE_SENIOR_INVESTIGATOR", "ROLE_MLRO"];
const LOG_ROLES: UserRole[] = ["ROLE_AUDITOR", "ROLE_MLRO"];
const MIN_REJECT = 20;

const STATE_LABEL: Record<NarrativeState, string> = {
  UNDER_HUMAN_REVIEW: "Menunggu tinjauan manusia",
  APPROVED_INTO_CASE: "Disetujui",
  EDITED_AND_APPROVED: "Disunting dan disetujui",
  REJECTED_DISCARDED: "Ditolak",
};
const FLAG_LABEL: Record<string, string> = {
  UNSUPPORTED_ENTITY: "Nama tidak ada di paket data",
  UNSUPPORTED_AMOUNT: "Nominal tidak ada di paket data",
  UNSUPPORTED_DATE: "Tanggal tidak ada di paket data",
  UNSUPPORTED_REFERENCE: "Referensi tidak ada di paket data",
  MISSING_CITATION: "Paragraf tanpa sitasi",
  PROHIBITED_CONCLUSION: "Kesimpulan terlarang",
  NON_APPROVED_VOCABULARY: "Istilah screening tidak disetujui",
};
const MUST_EDIT = new Set(["PROHIBITED_CONCLUSION", "NON_APPROVED_VOCABULARY"]);

function refusalGaps(error: unknown): string[] {
  if (!axios.isAxiosError(error)) return [];
  const detail = (error.response?.data as { detail?: { gaps?: { message: string }[] } } | undefined)?.detail;
  return detail?.gaps?.map((g) => g.message) ?? [];
}

export function NarrativePanel({ caseId, caseClosed }: { caseId: string; caseClosed: boolean }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const role = user?.role;
  const canRead = !!role && READ_ROLES.includes(role);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draft, setDraft] = useState<NarrativeSection[] | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [approveNote, setApproveNote] = useState("");

  const list = useQuery({
    queryKey: ["narratives", caseId],
    queryFn: () => fetchNarratives(caseId),
    enabled: canRead,
  });
  const activeId = selectedId ?? list.data?.[0]?.id ?? null;
  const detail = useQuery({
    queryKey: ["narrative", activeId],
    queryFn: () => fetchNarrative(activeId as string),
    enabled: canRead && activeId !== null,
  });
  const log = useQuery({
    queryKey: ["ai-log", caseId],
    queryFn: () => fetchUsageLog(caseId),
    enabled: !!role && LOG_ROLES.includes(role),
  });

  useEffect(() => {
    setDraft(null);
    setApproveNote("");
  }, [activeId]);

  function applied(updated: NarrativeDetail) {
    queryClient.setQueryData(["narrative", updated.id], updated);
    for (const key of ["narratives", "ai-log", "audit", "report-draft"]) {
      void queryClient.invalidateQueries({ queryKey: [key] });
    }
    setSelectedId(updated.id);
    setDraft(null);
  }

  const request = useMutation({ mutationFn: () => requestNarrative(caseId), onSuccess: applied });
  const resolve = useMutation({ mutationFn: (flagId: string) => resolveFlag(activeId as string, flagId), onSuccess: applied });
  const save = useMutation({ mutationFn: () => editNarrative(activeId as string, draft as NarrativeSection[]), onSuccess: applied });
  const approve = useMutation({
    mutationFn: () => approveNarrative(activeId as string, approveNote),
    onSuccess: (updated) => {
      applied(updated);
      setApproveNote("");
    },
  });
  const reject = useMutation({
    mutationFn: () => rejectNarrative(activeId as string, rejectReason.trim()),
    onSuccess: (n) => {
      applied(n);
      setRejectReason("");
    },
  });

  if (!canRead) return null;

  const n = detail.data;
  const reviewing = n?.state === "UNDER_HUMAN_REVIEW";
  const approved = n?.state === "APPROVED_INTO_CASE" || n?.state === "EDITED_AND_APPROVED";
  const canWork = !!role && WORK_ROLES.includes(role);
  const canApprove = !!role && APPROVE_ROLES.includes(role);
  const flagged = new Set(
    (n?.flags ?? []).filter((f) => f.state === "OPEN").map((f) => `${f.section_index}:${f.paragraph_index}`),
  );
  const gaps = refusalGaps(request.error);
  const mutationError = [resolve.error, save.error, approve.error, reject.error].find(Boolean);
  const rejectShort = rejectReason.trim().length < MIN_REJECT;

  return (
    <section className="card" aria-labelledby="narrative-heading">
      <div className="section-head">
        <div>
          <h2 id="narrative-heading">Draf narasi pemeriksaan</h2>
          <p className="muted">
            Disusun hanya dari data berkas ini dengan pemeriksaan grounding otomatis. Tidak dapat masuk ke draf laporan
            sebelum ditinjau dan disetujui pejabat berwenang.
          </p>
        </div>
        {canWork && !caseClosed && (
          <button type="button" disabled={request.isPending} onClick={() => request.mutate()}>
            {request.isPending ? "Menyusun…" : "Minta draf narasi"}
          </button>
        )}
      </div>

      {!!request.error && (
        <div className="error" role="alert">
          <p>{gaps.length > 0 ? "Draf belum dapat disusun karena masukan belum lengkap:" : errorMessage(request.error)}</p>
          {gaps.length > 0 && (
            <ul className="nv-gaps">
              {gaps.map((g) => <li key={g}>{g}</li>)}
            </ul>
          )}
        </div>
      )}

      {list.data && list.data.length === 0 && !request.error && (
        <div className="empty-state">
          <Icon name="file" size={28} />
          <h3>Belum ada draf narasi</h3>
          <p>Lampirkan setidaknya satu catatan atau bukti pada bagian di atas, lalu pilih “Minta draf narasi”.</p>
        </div>
      )}

      {list.data && list.data.length > 1 && (
        <ul className="nv-list" aria-label="Daftar draf narasi">
          {list.data.map((item) => (
            <li key={item.id}>
              <span>
                {formatDateTime(item.created_at)} · {item.requested_by_email} ·{" "}
                {item.provider === "TEMPLATE" ? "Templat" : "AI"}
              </span>
              <span>{STATE_LABEL[item.state]}</span>
              <button
                type="button"
                className={`button-secondary ${item.id === activeId ? "is-active" : ""}`}
                onClick={() => setSelectedId(item.id)}
              >
                Buka
              </button>
            </li>
          ))}
        </ul>
      )}

      {n && (
        <>
          <div className="section-head" style={{ marginBottom: "var(--space-3)" }}>
            <span
              className={`nv-banner ${
                approved ? "is-approved" : n.provider === "TEMPLATE" ? "is-template" : ""
              }`}
            >
              <Icon name={approved ? "check" : "info"} size={14} />
              {approved
                ? `Narasi disetujui (${n.provider === "TEMPLATE" ? "Templat tetap" : "Bantuan AI"})`
                : n.banner ?? n.provider_label}
            </span>
            <span className="muted small">
              {STATE_LABEL[n.state]}
              {n.decided_by_email ? ` oleh ${n.decided_by_email}` : ""}
            </span>
          </div>

          {approved && (
            <p className="graph-ok" style={{ marginBottom: "var(--space-3)" }}>
              Narasi yang disetujui otomatis disertakan pada bagian “Draf laporan regulator” di bawah.
            </p>
          )}
          {n.state === "REJECTED_DISCARDED" && n.decision_rationale && (
            <p className="muted">Alasan penolakan: {n.decision_rationale}</p>
          )}

          {n.flags.some((f) => f.state === "OPEN") && (
            <div className="nv-flags" role="alert">
              <strong>{n.open_flag_count} tanda grounding perlu diselesaikan sebelum persetujuan</strong>
              <ul>
                {n.flags
                  .filter((f) => f.state === "OPEN")
                  .map((f) => (
                    <li key={f.id}>
                      <span>
                        <strong>{FLAG_LABEL[f.flag_type] ?? f.flag_type}:</strong> “{f.extracted_value}”{" "}
                        <span className="muted">
                          (bagian {f.section_index + 1}, paragraf {f.paragraph_index + 1})
                        </span>
                      </span>
                      {reviewing &&
                        canWork &&
                        (MUST_EDIT.has(f.flag_type) ? (
                          <span className="muted">Sunting teksnya</span>
                        ) : (
                          <button
                            type="button"
                            className="button-secondary"
                            disabled={resolve.isPending}
                            onClick={() => resolve.mutate(f.id)}
                          >
                            Terima sebagai parafrasa
                          </button>
                        ))}
                    </li>
                  ))}
              </ul>
            </div>
          )}

          {(draft ?? n.sections).map((section, si) => (
            <div className="nv-section" key={section.name}>
              <h4>{si + 1}. {section.name}</h4>
              {section.paragraphs.map((p, pi) => (
                <div
                  key={pi}
                  className={`nv-paragraph ${flagged.has(`${si}:${pi}`) ? "is-flagged" : ""}`}
                >
                  {draft ? (
                    <textarea
                      rows={3}
                      value={p.text}
                      aria-label={`${section.name}, paragraf ${pi + 1}`}
                      onChange={(e) =>
                        setDraft(
                          draft.map((s, i) =>
                            i !== si
                              ? s
                              : {
                                  ...s,
                                  paragraphs: s.paragraphs.map((q, j) =>
                                    j !== pi ? q : { ...q, text: e.target.value },
                                  ),
                                },
                          ),
                        )
                      }
                    />
                  ) : (
                    p.text
                  )}
                  {p.citations.length > 0 && (
                    <div className="nv-cites">
                      {p.citations.map((c) => (
                        <span className="nv-cite" key={`${c.type}:${c.id}`}>
                          {n.source_labels[`${c.type}:${c.id}`] ?? `${c.type} · ${c.id.slice(0, 8)}`}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          ))}

          {n.edited && (
            <details className="graph-table">
              <summary>Teks asli yang dihasilkan (tersimpan berdampingan, tidak berubah)</summary>
              {n.generated_sections.map((s) => (
                <div className="nv-section" key={s.name}>
                  <h4>{s.name}</h4>
                  {s.paragraphs.map((p, i) => (
                    <div className="nv-paragraph" key={i}>{p.text}</div>
                  ))}
                </div>
              ))}
            </details>
          )}

          {!!mutationError && <p className="error" role="alert">{errorMessage(mutationError)}</p>}

          {reviewing && (
            <>
              {canApprove && !draft && (
                <div style={{ marginTop: "var(--space-4)", maxWidth: 560 }}>
                  <label htmlFor="narrative-approve-note">
                    Catatan persetujuan (opsional)
                    <input
                      id="narrative-approve-note"
                      value={approveNote}
                      onChange={(e) => setApproveNote(e.target.value)}
                      placeholder="Contoh: Telah dicocokkan dengan bukti dan catatan pemeriksa"
                    />
                  </label>
                </div>
              )}
              <div className="nv-actions">
                {canWork && !draft && (
                  <button
                    type="button"
                    className="button-secondary"
                    onClick={() =>
                      setDraft(n.sections.map((s) => ({ ...s, paragraphs: s.paragraphs.map((p) => ({ ...p })) })))
                    }
                  >
                    Sunting teks
                  </button>
                )}
                {draft && (
                  <>
                    <button type="button" disabled={save.isPending} onClick={() => save.mutate()}>
                      {save.isPending ? "Menyimpan…" : "Simpan suntingan"}
                    </button>
                    <button type="button" className="button-secondary" onClick={() => setDraft(null)}>
                      Batal
                    </button>
                  </>
                )}
                {canApprove && !draft && (
                  <button
                    type="button"
                    disabled={n.open_flag_count > 0 || approve.isPending}
                    title={n.open_flag_count > 0 ? "Selesaikan semua tanda terlebih dahulu" : undefined}
                    onClick={() => approve.mutate()}
                  >
                    <Icon name="check" size={16} />
                    {approve.isPending ? "Menyetujui…" : "Setujui narasi"}
                  </button>
                )}
              </div>
            </>
          )}

          {reviewing && canWork && !draft && (
            <details className="nv-reject">
              <summary>Tolak draf narasi ini</summary>
              <form
                className="stack"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!rejectShort && !reject.isPending) reject.mutate();
                }}
              >
                <label htmlFor="narrative-reject">
                  Alasan penolakan (wajib dicatat di log AI, minimal {MIN_REJECT} karakter)
                  <textarea
                    id="narrative-reject"
                    rows={2}
                    value={rejectReason}
                    onChange={(e) => setRejectReason(e.target.value)}
                    placeholder="Jelaskan mengapa draf ini tidak digunakan…"
                  />
                </label>
                <div className="review-reason-guidance">
                  <span>Minimal {MIN_REJECT} karakter.</span>
                  <span className={rejectShort ? "muted" : "ok"} aria-live="polite">
                    {rejectReason.trim().length}/{MIN_REJECT}
                  </span>
                </div>
                <button type="submit" className="button-secondary" disabled={rejectShort || reject.isPending}>
                  {reject.isPending ? "Menolak…" : "Tolak draf"}
                </button>
              </form>
            </details>
          )}

          <p className="signal-notice">
            Paket data yang dilihat penyusun draf disimpan apa adanya (sidik{" "}
            <span className="mono">{n.package_hash.slice(0, 12)}…</span>). Keputusan tetap pada manusia.
          </p>
        </>
      )}

      {log.data && log.data.items.length > 0 && (
        <details className="graph-table">
          <summary>Catatan penggunaan AI ({log.data.total.toLocaleString("id-ID")})</summary>
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>Waktu</th>
                  <th>Peristiwa</th>
                  <th>Oleh</th>
                  <th>Sumber</th>
                  <th className="num">Tanda</th>
                </tr>
              </thead>
              <tbody>
                {log.data.items.map((e) => (
                  <tr key={e.id}>
                    <td>{formatDateTime(e.created_at)}</td>
                    <td>{e.event_type}{e.fallback_used ? " (templat pengganti)" : ""}</td>
                    <td>{e.actor_email}</td>
                    <td>{e.provider ?? "—"}</td>
                    <td className="num">{e.flags_raised}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </section>
  );
}
