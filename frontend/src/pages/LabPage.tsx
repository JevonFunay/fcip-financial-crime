import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";

import {
  applyLabJoinPlan,
  fetchLabDataset,
  fetchLabDatasets,
  fetchLabEda,
  fetchLabModels,
  fetchLabOptions,
  fetchLabRun,
  saveLabCleansing,
  saveLabMapping,
  saveLabModel,
  suggestLabWithLlm,
  trainLabModels,
  uploadLabDataset,
} from "../api/lab";
import { errorMessage } from "../api/errors";
import { Icon } from "../components/Icon";
import { ModelApprovalPanel, MonitorPanel } from "../components/LabDeploy";
import { useAuth } from "../context/AuthContext";
import { formatDateTime } from "../format";
import { featureDisplayName, featureExplanation, patternTitle } from "../explanations";
import type {
  LabCategoricalEncoding,
  LabCleansingAction,
  LabCleansingReport,
  LabContextType,
  LabCurvePoint,
  LabDataset,
  LabEdaColumnProfile,
  LabImbalanceDiagnosis,
  LabImbalanceStrategy,
  LabJoinStepIn,
  LabLlmSuggestOut,
  LabMappingIn,
  LabModelResult,
  LabModelsResponse,
  LabOptions,
  LabRanking,
  LabRun,
  LabSavedModel,
  LabScaler,
  LabStability,
} from "../types/lab";
import "../lab.css";

const WRITER_ROLES = ["ROLE_DATA_OPS", "ROLE_ANALYST"];
const POSITIVE_DEFAULTS = new Set(["1", "true", "yes", "y", "t", "fraud", "ya"]);
const BINARY_PAIRS: Record<string, string> = {
  "1": "0", "0": "1", true: "false", false: "true", yes: "no", no: "yes",
  y: "n", n: "y", t: "f", f: "t", ya: "tidak", tidak: "ya",
};
const NONE = "";
const MODEL_HELP: Record<string, string> = {
  logistic_regression: "Menimbang indikator satu per satu untuk membandingkan pola dengan jawaban acuan.",
  lightgbm: "Mempelajari gabungan beberapa indikator dari contoh yang sudah memiliki jawaban acuan.",
  isolation_forest: "Mencari contoh yang paling berbeda dari kelompok lainnya. Berbeda belum tentu berarti bermasalah.",
};
const GROUP_HELP: Record<string, string> = {
  nominal: "Nilai transaksi dan arah dana: masuk atau keluar.",
  riwayat: "Jumlah, nilai, dan jeda transaksi sebelumnya pada rekening yang sama.",
  penyimpangan: "Perbandingan dengan kebiasaan rekening sendiri. Pembanding ini belum tersedia jika riwayat belum cukup.",
  kecepatan: "Jumlah transaksi dan dana keluar dalam satu jam atau 24 jam terakhir.",
  waktu: "Jam transaksi, jika waktu dan zona waktunya tersedia.",
  kanal: "Seberapa sering kanal yang sama muncul dalam contoh pelatihan.",
  kebaruan: "Apakah perangkat, alamat jaringan (IP), lokasi, atau merchant baru pertama kali terlihat pada rekening tersebut.",
  sesi: "Informasi sesi yang disediakan sumber, seperti percobaan masuk, durasi, dan saldo tercatat.",
};
const FIELD_NOTES: Record<string, string> = {
  transaction_type: "Jenis aktivitas yang dicatat sumber, misalnya transfer atau pembayaran.",
  device_ref: "Kode pengenal perangkat yang digunakan. Bukan nama pemilik perangkat.",
  merchant_ref: "Kode toko atau merchant yang terkait dengan transaksi.",
  ip_address: "Alamat jaringan (IP) yang dicatat sumber saat transaksi atau sesi berlangsung.",
  location: "Lokasi yang dicatat sumber, misalnya kota. Aplikasi tidak menebak lokasi yang tidak tersedia.",
  counterparty_country: "Negara pihak lawan transaksi, menggunakan kode dua huruf pada sumber.",
  source_status: "Status transaksi yang dicatat sumber. Ini bukan hasil penilaian aplikasi.",
  login_attempts: "Banyaknya percobaan masuk yang dicatat sumber.",
  transaction_duration: "Lama transaksi yang dicatat sumber; pastikan satuannya dipahami sebelum memakai data.",
  account_balance: "Saldo rekening yang tercatat pada sumber data.",
};
const CATEGORY_NAMES: Record<string, string> = {
  ATO: "Contoh terkait pengambilalihan akun", VELOCITY: "Transaksi beruntun",
  STRUCTURING: "Pembagian nominal transaksi", MULE: "Aliran dana perantara",
  DORMANT: "Aktivitas setelah jeda", LOOKALIKE: "Contoh sah yang mirip pola",
  NORMAL: "Normal menurut review",
};
function categoryName(code: string): string {
  return CATEGORY_NAMES[code] ?? (/^P\d{2}$/.test(code) ? patternTitle(code) : code);
}

function binaryNegatives(values: string[], positives: string[]): string[] {
  const paired = new Set(positives.map((value) => BINARY_PAIRS[value.trim().toLowerCase()]).filter(Boolean));
  return values.filter((value) => paired.has(value.trim().toLowerCase()));
}

function pct(value: number | null | undefined, digits = 1): string {
  return typeof value === "number" && Number.isFinite(value)
    ? `${(100 * value).toLocaleString("id-ID", { minimumFractionDigits: digits, maximumFractionDigits: digits })}%`
    : "–";
}

function num(value: number | null | undefined, digits = 0): string {
  return typeof value === "number" && Number.isFinite(value)
    ? value.toLocaleString("id-ID", { minimumFractionDigits: digits, maximumFractionDigits: digits })
    : "–";
}

function dec(value: number | null | undefined, digits = 3): string {
  return num(value, digits);
}

/** Model scores can crowd near 0 or 1, so show enough digits to tell neighbouring points apart. */
function threshold(value: number): string {
  const digits = value >= 0.01 && value <= 0.99 ? 4 : 6;
  return Number(value.toPrecision(digits)).toLocaleString("id-ID", { maximumSignificantDigits: digits });
}

function dateOnly(iso: string | null): string {
  return iso ? new Date(iso).toLocaleDateString("id-ID", { dateStyle: "medium" }) : "–";
}

function kindLabel(kind: string): string {
  return kind === "supervised" ? "Belajar dari jawaban acuan" : "Belajar dari pola data";
}

function pointAccuracy(p: Partial<LabCurvePoint> | null | undefined): number | null {
  if (!p) return null;
  if (typeof p.accuracy === "number" && Number.isFinite(p.accuracy)) return p.accuracy;
  if (
    typeof p.tp === "number" &&
    typeof p.fp === "number" &&
    typeof p.fn === "number" &&
    typeof p.tn === "number"
  ) {
    const total = p.tp + p.fp + p.fn + p.tn;
    return total > 0 ? (p.tp + p.tn) / total : null;
  }
  return null;
}

function signedPp(delta: number | null | undefined): string {
  if (typeof delta !== "number" || !Number.isFinite(delta)) return "–";
  const sign = delta > 0 ? "+" : delta < 0 ? "−" : "";
  return `${sign}${(Math.abs(delta) * 100).toLocaleString("id-ID", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} pp`;
}

function signedDec(delta: number | null | undefined, digits = 3): string {
  if (typeof delta !== "number" || !Number.isFinite(delta)) return "–";
  const sign = delta > 0 ? "+" : delta < 0 ? "−" : "";
  return `${sign}${Math.abs(delta).toLocaleString("id-ID", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;
}

function stabilityBadgeClass(status: LabStability["status"] | undefined): string {
  if (status === "STABLE") return "badge-green";
  if (status === "MODERATE_DRIFT") return "badge-amber";
  if (status === "OVERFIT_RISK") return "badge-red";
  return "";
}

function imbalanceBadgeClass(severity: LabImbalanceDiagnosis["severity"] | undefined): string {
  if (severity === "BALANCED") return "badge-green";
  if (severity === "MODERATE") return "badge-amber";
  if (severity === "HIGH" || severity === "EXTREME") return "badge-red";
  return "";
}

const ENCODING_LABELS: Record<string, string> = {
  frequency: "Frequency Encoding",
  one_hot: "One-Hot Encoding",
};
const SCALER_LABELS: Record<string, string> = {
  standard: "StandardScaler",
  robust: "RobustScaler",
  minmax: "MinMaxScaler",
  none: "Tanpa Scaling",
};
const IMBALANCE_LABELS: Record<string, string> = {
  class_weight: "Class Weight",
  smote: "SMOTE",
  undersampling: "Undersampling",
  none: "None",
};
const CONTEXT_LABELS: Record<LabContextType, string> = {
  FRAUD: "Fraud (Per Transaksi)",
  AML: "AML (Per Akun-Minggu)",
};
const CLEANSING_ACTION_LABELS: Record<LabCleansingAction, string> = {
  none: "Biarkan",
  median: "Imputasi Median",
  mean: "Imputasi Mean",
  mode: "Imputasi Modus",
  UNKNOWN: "Isi 'UNKNOWN'",
  drop_rows: "Hapus Baris",
};
const DTYPE_LABELS: Record<LabEdaColumnProfile["inferred_dtype"], string> = {
  numeric: "Numerik",
  datetime: "Tanggal/Waktu",
  categorical: "Kategori",
  identifier: "ID / Teks Unik",
  empty: "Kosong",
};

function EvaluationGuide() {
  return <details className="lab-glossary">
    <summary><Icon name="info" size={17} /> Panduan metrik evaluasi (Validation vs. Testing)</summary>
    <dl>
      <div><dt>PR-AUC</dt><dd>Area di bawah kurva Precision–Recall (Average Precision). Metrik utama untuk data tidak seimbang guna membandingkan kemampuan ranking antar algoritma di semua threshold.</dd></div>
      <div><dt>Precision</dt><dd>Dari semua transaksi yang ditandai positif oleh model, berapa proporsi yang benar-benar berlabel positif (<code>TP / (TP + FP)</code>).</dd></div>
      <div><dt>Recall</dt><dd>Dari seluruh transaksi berlabel positif pada data acuan, berapa proporsi yang berhasil ditangkap model (<code>TP / (TP + FN)</code>).</dd></div>
      <div><dt>F1-Score</dt><dd>Rata-rata harmonik Precision dan Recall. Titik F1-Score tertinggi pada <strong>Validation</strong> menjadi saran awal threshold.</dd></div>
      <div><dt>Accuracy</dt><dd>Proporsi keseluruhan prediksi yang tepat (<code>(TP + TN) / Total</code>). Pada kasus kelas tidak seimbang, wajib dibaca bersama PR-AUC, Precision, dan Recall.</dd></div>
      <div><dt>Confusion Matrix</dt><dd>Matriks 2×2 (<code>TP</code>, <code>FP</code>, <code>FN</code>, <code>TN</code>) untuk melihat rincian hasil prediksi pada <strong>Validation</strong> dan <strong>Testing</strong> serta mendeteksi indikasi overfitting.</dd></div>
    </dl>
    <p>Semua metrik dihitung terhadap label pada data contoh/simulasi. Skor model membantu investigasi dan bukan bukti perbuatan salah.</p>
  </details>;
}

// --- stepper -------------------------------------------------------------------------------------

const STEPS = [
  { title: "Siapkan contoh", hint: "Unggah data berlabel" },
  { title: "Cocokkan kolom", hint: "Kenali isi data" },
  { title: "Pelajari pola", hint: "Bandingkan pendekatan" },
  { title: "Lihat hasil", hint: "Pilih batas penandaan" },
  { title: "Simpan rancangan", hint: "Kunci uji akhir" },
  { title: "Minta persetujuan", hint: "Ditinjau orang kedua" },
  { title: "Periksa data baru", hint: "Pakai versi disetujui" },
];

function Stepper({ reached, onStep }: { reached: number; onStep: (index: number) => void }) {
  return (
    <ol className="lab-stepper" aria-label="Langkah lab model">
      {STEPS.map((step, index) => {
        const state = index < reached ? "is-done" : index === reached ? "is-current" : "is-locked";
        return (
          <li key={step.title} className={`lab-step ${state}`} aria-current={index === reached ? "step" : undefined}>
            <button type="button" onClick={() => onStep(index)} disabled={index > reached && index < 5} aria-label={`Langkah ${index + 1}: ${step.title}`}>
              <span className="lab-step-number">{index < reached ? <Icon name="check" size={14} /> : index + 1}</span>
              <span><strong>{step.title}</strong><small>{step.hint}</small></span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}

function ProgressNavigation({ reached, onStep }: { reached: number; onStep: (index: number) => void }) {
  const current = Math.min(reached, STEPS.length - 1);
  return <>
    <div className="lab-desktop-progress"><Stepper reached={reached} onStep={onStep} /></div>
    <div className="lab-mobile-progress">
      <details>
        <summary>
          <span className="lab-mobile-progress-number">{reached >= STEPS.length ? <Icon name="check" size={17} /> : current + 1}</span>
          <span><small>Langkah {current + 1} dari {STEPS.length}</small><strong>{reached >= STEPS.length ? "Unggahan baru selesai diperiksa" : STEPS[current].title}</strong><span className="lab-progress-expand">Lihat semua langkah</span><span className="lab-progress-collapse">Sembunyikan langkah</span></span>
          <Icon name="chevron" size={18} />
        </summary>
        <Stepper reached={reached} onStep={onStep} />
      </details>
    </div>
  </>;
}

// --- step 1: dataset -----------------------------------------------------------------------------

function DatasetStep({
  options,
  datasets,
  selectedId,
  canWrite,
  onSelect,
}: {
  options: LabOptions;
  datasets: LabDataset[];
  selectedId: string | null;
  canWrite: boolean;
  onSelect: (id: string) => void;
}) {
  const queryClient = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [name, setName] = useState("");
  const [dragging, setDragging] = useState(false);
  const [fileError, setFileError] = useState("");
  const upload = useMutation({
    mutationFn: () => uploadLabDataset(files, name),
    onSuccess: (dataset) => {
      queryClient.setQueryData(["lab-dataset", dataset.id], dataset);
      void queryClient.invalidateQueries({ queryKey: ["lab-datasets"] });
      setFiles([]);
      setName("");
      if (fileInput.current) fileInput.current.value = "";
      onSelect(dataset.id);
    },
  });
  const maxMb = Math.round(options.max_upload_bytes / (1024 * 1024));

  function chooseFiles(incoming: FileList | File[] | null | undefined, { append = false } = {}) {
    setFileError("");
    upload.reset();
    if (!incoming || incoming.length === 0) return;
    const picked = Array.from(incoming);
    for (const candidate of picked) {
      if (!/\.(csv|parquet)$/i.test(candidate.name)) {
        setFileError(`File '${candidate.name}' tidak didukung. Pilih file berformat .csv atau .parquet.`);
        return;
      }
      if (candidate.size > options.max_upload_bytes) {
        setFileError(`File '${candidate.name}' melebihi batas ${maxMb} MB.`);
        return;
      }
    }
    setFiles((prev) => {
      const merged = append ? [...prev] : [];
      for (const f of picked) {
        const idx = merged.findIndex((existing) => existing.name === f.name);
        if (idx >= 0) merged[idx] = f;
        else merged.push(f);
      }
      if (merged.length > 10) {
        setFileError("Maksimal 10 file mentah dalam satu unggahan multi-tabel.");
        return merged.slice(0, 10);
      }
      return merged;
    });
  }

  function removeFile(targetName: string) {
    setFiles((prev) => prev.filter((f) => f.name !== targetName));
    if (fileInput.current) fileInput.current.value = "";
  }

  const totalSizeMb = files.reduce((acc, f) => acc + f.size, 0) / (1024 * 1024);

  return (
    <section className="card lab-section" aria-labelledby="lab-step-1">
      <div className="section-head">
        <div>
          <span className="section-kicker">LANGKAH 1</span>
          <h2 id="lab-step-1">Mulai dari contoh yang sudah ditinjau</h2>
          <p>
            Unggah <strong>1 file CSV/Parquet</strong> atau <strong>beberapa tabel mentah sekaligus</strong> (mis. mutasi transaksi + mutasi transfer + master rekening + kasus fraud). Sistem otomatis membuat query SQL (<code>UNION ALL</code> &amp; <code>LEFT JOIN</code>) yang dapat diedit sebelum masuk ke Mapping &amp; EDA.
          </p>
        </div>
        <span className="badge badge-blue">1 atau multi-tabel · {maxMb} MB/file</span>
      </div>
      <div className="lab-dataset-grid">
        {canWrite && (
          <form
            className="lab-upload"
            onSubmit={(event) => {
              event.preventDefault();
              if (files.length > 0 && !upload.isPending) upload.mutate();
            }}
          >
            <div
              className={`upload-drop ${dragging ? "is-dragging" : ""}`}
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                chooseFiles(event.dataTransfer.files, { append: files.length > 0 });
              }}
            >
              <Icon name={files.length > 0 ? "file" : "upload"} size={24} />
              <div>
                <strong>
                  {files.length === 0
                    ? "Pilih 1 file atau beberapa tabel mentah sekaligus"
                    : files.length === 1
                      ? files[0].name
                      : `${files.length} tabel mentah dipilih (Auto-Join aktif)`}
                </strong>
                <p>
                  {files.length > 0
                    ? `${totalSizeMb.toLocaleString("id-ID", { maximumFractionDigits: 2 })} MB total · siap diunggah`
                    : "CSV atau Parquet: bisa langsung 1 tabel gabungan, atau beberapa tabel terpisah (transaksi, akun/nasabah, label kasus)."}
                </p>
                <div className="lab-upload-controls">
                  <label htmlFor="lab-file" className="file-select">
                    {files.length > 0 ? "Tambah / ganti file" : "Pilih file (bisa >1)"}
                  </label>
                  {files.length > 0 && (
                    <button
                      type="button"
                      className="button-secondary lab-clear-files"
                      onClick={() => {
                        setFiles([]);
                        if (fileInput.current) fileInput.current.value = "";
                      }}
                    >
                      Kosongkan
                    </button>
                  )}
                </div>
                <input
                  id="lab-file"
                  ref={fileInput}
                  className="sr-only"
                  type="file"
                  multiple
                  accept=".csv,text/csv,.parquet"
                  onChange={(event) => chooseFiles(event.target.files, { append: files.length > 0 })}
                />
              </div>
            </div>
            {files.length > 0 && (
              <ul className="lab-file-chips" aria-label="Daftar file siap unggah">
                {files.map((f) => (
                  <li key={f.name} className="lab-file-chip">
                    <Icon name="file" size={14} />
                    <span className="mono">{f.name}</span>
                    <small>({(f.size / 1024).toLocaleString("id-ID", { maximumFractionDigits: 1 })} KB)</small>
                    <button
                      type="button"
                      className="lab-chip-remove"
                      aria-label={`Hapus ${f.name}`}
                      onClick={() => removeFile(f.name)}
                    >
                      <Icon name="close" size={13} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <label>
              Nama kumpulan contoh
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="Opsional, misalnya: Data Mentah Bank (3 Tabel)"
              />
            </label>
            <button type="submit" disabled={files.length === 0 || upload.isPending}>
              <Icon name="upload" size={16} />
              {upload.isPending
                ? files.length > 1
                  ? "Menggabungkan & membaca multi-tabel..."
                  : "Membaca contoh transaksi..."
                : files.length > 1
                  ? `Unggah & Auto-Join (${files.length} tabel)`
                  : "Unggah contoh transaksi"}
            </button>
            {fileError && <p className="error" role="alert">{fileError}</p>}
            {upload.error && <p className="error" role="alert">{errorMessage(upload.error)}</p>}
          </form>
        )}
        <div className="lab-dataset-list">
          <h3>Atau lanjutkan contoh tersimpan</h3>
          {datasets.length === 0 ? (
            <p className="muted">Belum ada kumpulan contoh. {canWrite ? "Pilih file di sebelah untuk memulai." : "Petugas data atau analis dapat menambahkan contoh berlabel."}</p>
          ) : (
            <ul>
              {datasets.map((dataset) => (
                <li key={dataset.id}>
                  <button
                    type="button"
                    className={`lab-dataset-item ${dataset.id === selectedId ? "is-selected" : ""}`}
                    onClick={() => onSelect(dataset.id)}
                    aria-pressed={dataset.id === selectedId}
                  >
                    <span>
                      <strong>{dataset.name}</strong>
                      <small>
                        {dataset.source_files_meta && dataset.source_files_meta.length > 1
                          ? `${dataset.source_files_meta.length} TABEL · `
                          : `${dataset.file_format.toUpperCase()} · `}
                        {num(dataset.row_count)} baris · {dataset.runs.length} percobaan ·{" "}
                        {formatDateTime(dataset.created_at)}
                      </small>
                    </span>
                    <span className={`badge ${dataset.status === "MAPPED" ? "badge-green" : "badge-amber"}`}>
                      {dataset.status === "MAPPED" ? "Kolom dicocokkan" : "Cocokkan kolom"}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}

// --- step 1b: multi-table auto-join inspector & editor -------------------------------------------

const ROLE_LABELS: Record<string, string> = {
  transaction: "Tabel Utama (Transaksi)",
  reference: "Tabel Referensi / Master",
  label: "Tabel Label Kasus",
};

function MultiTableJoinPanel({
  dataset,
  canWrite,
  onLlmSuggestion,
}: {
  dataset: LabDataset;
  canWrite: boolean;
  onLlmSuggestion: (suggestion: LabLlmSuggestOut) => void;
}) {
  const queryClient = useQueryClient();
  const sources = dataset.source_files_meta ?? [];
  const plan = dataset.join_plan;
  const locked = dataset.evaluation?.state !== "UNCONFIGURED" || dataset.runs.length > 0;
  const editable = canWrite && !locked;

  const [baseTable, setBaseTable] = useState(() => plan?.base_table ?? sources[0]?.table_name ?? "");
  const [unionTables, setUnionTables] = useState<string[]>(() =>
    plan?.union_tables?.length ? plan.union_tables : [plan?.base_table ?? sources[0]?.table_name ?? ""].filter(Boolean),
  );
  const [steps, setSteps] = useState<LabJoinStepIn[]>(() =>
    (plan?.steps ?? []).map((s) => ({
      left_table: s.left_table,
      right_table: s.right_table,
      left_key: s.left_key,
      right_key: s.right_key,
      join_type: s.join_type,
      is_label_table: s.is_label_table,
      reason: s.reason ?? null,
    })),
  );
  const [sqlTab, setSqlTab] = useState<"training" | "inference">("training");
  const [joinSqlText, setJoinSqlText] = useState(() => dataset.join_sql ?? plan?.join_sql ?? "");
  const [inferenceSqlText, setInferenceSqlText] = useState(() => dataset.inference_sql ?? plan?.inference_sql ?? "");
  const [infSqlEdited, setInfSqlEdited] = useState(false);
  const [planSource, setPlanSource] = useState<"manual" | "manual_sql" | "heuristic" | "llm">("manual");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  useEffect(() => {
    setBaseTable(plan?.base_table ?? sources[0]?.table_name ?? "");
    setUnionTables(
      plan?.union_tables?.length ? plan.union_tables : [plan?.base_table ?? sources[0]?.table_name ?? ""].filter(Boolean),
    );
    setSteps(
      (plan?.steps ?? []).map((s) => ({
        left_table: s.left_table,
        right_table: s.right_table,
        left_key: s.left_key,
        right_key: s.right_key,
        join_type: s.join_type,
        is_label_table: s.is_label_table,
        reason: s.reason ?? null,
      })),
    );
    setJoinSqlText(dataset.join_sql ?? plan?.join_sql ?? "");
    setInferenceSqlText(dataset.inference_sql ?? plan?.inference_sql ?? "");
    setInfSqlEdited(false);
    setPlanSource("manual");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dataset.id, plan?.revision, dataset.join_sql, dataset.inference_sql]);

  const colsByTable = useMemo(() => {
    const out: Record<string, string[]> = {};
    for (const s of sources) out[s.table_name] = s.columns;
    if (unionTables.length > 1) {
      const merged: string[] = [];
      for (const ut of unionTables) {
        for (const c of out[ut] ?? []) {
          if (!merged.includes(c)) merged.push(c);
        }
      }
      out["combined_events"] = merged;
    }
    return out;
  }, [sources, unionTables]);

  const runSqlMutation = useMutation({
    mutationFn: () =>
      applyLabJoinPlan(dataset.id, {
        base_table: baseTable,
        union_tables: unionTables,
        steps,
        custom_sql: joinSqlText,
        inference_sql: infSqlEdited && inferenceSqlText.trim() ? inferenceSqlText : null,
        source: planSource === "llm" ? "llm" : "manual_sql",
      }),
    onSuccess: (resp) => {
      setStatusMsg(
        `Query SQL berhasil dijalankan (${(resp.join_report.sql_engine ?? "sql").toUpperCase()}): ` +
        `${num(resp.join_report.result_rows)} baris × ${resp.join_report.result_columns} kolom.`,
      );
      queryClient.setQueryData(["lab-dataset", resp.dataset.id], resp.dataset);
      void queryClient.invalidateQueries({ queryKey: ["lab-datasets"] });
      void queryClient.invalidateQueries({ queryKey: ["lab-eda", resp.dataset.id] });
    },
  });

  const applyVisualJoin = useMutation({
    mutationFn: () =>
      applyLabJoinPlan(dataset.id, {
        base_table: baseTable,
        union_tables: unionTables,
        steps,
        source: planSource === "llm" ? "llm" : "manual",
      }),
    onSuccess: (resp) => {
      setStatusMsg(
        `Rencana visual & SQL berhasil diperbarui (${(resp.join_report.sql_engine ?? "sql").toUpperCase()}): ` +
        `${num(resp.join_report.result_rows)} baris × ${resp.join_report.result_columns} kolom.`,
      );
      queryClient.setQueryData(["lab-dataset", resp.dataset.id], resp.dataset);
      void queryClient.invalidateQueries({ queryKey: ["lab-datasets"] });
      void queryClient.invalidateQueries({ queryKey: ["lab-eda", resp.dataset.id] });
    },
  });

  const askLlm = useMutation({
    mutationFn: () => suggestLabWithLlm(dataset.id),
    onSuccess: (resp) => {
      onLlmSuggestion(resp);
      if (resp.join_plan) {
        setBaseTable(resp.join_plan.base_table);
        setUnionTables(
          resp.join_plan.union_tables?.length ? resp.join_plan.union_tables : [resp.join_plan.base_table],
        );
        setSteps(
          resp.join_plan.steps.map((s) => ({
            left_table: s.left_table,
            right_table: s.right_table,
            left_key: s.left_key,
            right_key: s.right_key,
            join_type: s.join_type,
            is_label_table: s.is_label_table,
            reason: s.reason ?? null,
          })),
        );
      }
      if (resp.join_sql) setJoinSqlText(resp.join_sql);
      if (resp.inference_sql) {
        setInferenceSqlText(resp.inference_sql);
        setInfSqlEdited(false);
      }
      setPlanSource(resp.source === "llm" ? "llm" : "heuristic");
      setStatusMsg(
        `SQL & saran pemetaan dari ${resp.source === "llm" ? `AI (${resp.model_id})` : "Heuristik Deterministik"} dimuat. Klik "Jalankan Query" untuk menerapkan.`,
      );
    },
  });

  if (sources.length < 2) return null;

  const busy = runSqlMutation.isPending || applyVisualJoin.isPending || askLlm.isPending;
  const usedTables = new Set([...unionTables, ...steps.map((s) => s.right_table)]);
  const unjoinedCandidates = sources.filter((s) => !usedTables.has(s.table_name));
  const engineLabel = (plan?.sql_engine ?? "duckdb").toLowerCase() === "sqlite3" ? "SQLite In-Memory" : "DuckDB In-Memory";

  function availableLeftTablesFor(stepIdx: number): string[] {
    const seen = unionTables.length > 1 ? ["combined_events"] : [baseTable];
    for (let i = 0; i < stepIdx; i++) {
      if (steps[i]?.right_table && !seen.includes(steps[i].right_table)) {
        seen.push(steps[i].right_table);
      }
    }
    return seen;
  }

  function addStepForTable(tableName: string) {
    const meta = sources.find((s) => s.table_name === tableName);
    const defaultLeft = unionTables.length > 1 ? "combined_events" : baseTable;
    const leftCols = colsByTable[defaultLeft] ?? [];
    const rightCols = meta?.columns ?? [];
    setSteps((prev) => [
      ...prev,
      {
        left_table: defaultLeft,
        right_table: tableName,
        left_key: leftCols[0] ?? "",
        right_key: rightCols[0] ?? "",
        join_type: "left",
        is_label_table: meta?.role_guess === "label",
      },
    ]);
    setPlanSource("manual");
  }

  function toggleUnionTable(tname: string) {
    if (tname === baseTable) return;
    setUnionTables((prev) => {
      const exists = prev.includes(tname);
      const next = exists ? prev.filter((x) => x !== tname) : [...prev, tname];
      if (!exists) {
        setSteps((curr) => curr.filter((s) => s.right_table !== tname));
      }
      return next;
    });
    setPlanSource("manual");
  }

  return (
    <section className="card lab-section" id="lab-step-join" aria-labelledby="lab-join-title">
      <div className="section-head">
        <div>
          <span className="section-kicker">LANGKAH 1B · SQL QUERY BUILDER &amp; AUTO-JOIN</span>
          <h2 id="lab-join-title">Penggabungan Multi-Tabel ({sources.length} file mentah)</h2>
          <p>
            Tabel mentah digabungkan memakai mesin SQL in-memory (mendukung <code>UNION ALL</code> &amp; <code>LEFT JOIN</code>) menjadi{" "}
            <strong>{num(dataset.row_count)} baris × {dataset.columns.length} kolom</strong>. Query baca-saja (<code>SELECT</code> only) dapat dilihat dan diedit langsung sebelum masuk ke Mapping &amp; EDA.
          </p>
        </div>
        <div className="lab-sql-badges">
          <span className="badge badge-blue">{engineLabel}</span>
          <span className="badge badge-green">READ-ONLY (SELECT)</span>
          <span className="badge">
            {plan?.source === "llm" ? "Saran AI (LLM)" : plan?.source === "manual_sql" ? "Edit Manual SQL" : "Auto-Generate"}
          </span>
        </div>
      </div>

      {locked && (
        <p className="notice lab-note">
          Query SQL dan rencana penggabungan sudah dikunci setelah pelatihan dimulai agar konsisten dengan model dan monitoring.
        </p>
      )}

      <div className="lab-source-tables">
        {sources.map((src) => {
          const inUnion = unionTables.includes(src.table_name);
          const isBase = src.table_name === baseTable;
          const isLabel = steps.some((s) => s.right_table === src.table_name && s.is_label_table);
          return (
            <div key={src.table_name} className={`lab-source-card ${inUnion ? "is-base" : ""}`}>
              <div className="lab-source-head">
                <strong className="mono">{src.table_name}</strong>
                <span className={`badge ${inUnion ? "badge-blue" : isLabel ? "badge-amber" : ""}`}>
                  {unionTables.length > 1 && inUnion
                    ? "UNION ALL · Event"
                    : isBase
                      ? "Tabel Utama"
                      : isLabel
                        ? "Tabel Label"
                        : ROLE_LABELS[src.role_guess] ?? "Referensi"}
                </span>
              </div>
              <small className="muted">
                {src.file_name} · {num(src.row_count)} baris · {src.columns.length} kolom
              </small>
              <div className="lab-source-cols">
                {src.columns.slice(0, 6).map((c) => (
                  <span key={c} className="lab-eda-chip mono">{c}</span>
                ))}
                {src.columns.length > 6 && <span className="small muted">+{src.columns.length - 6} lagi</span>}
              </div>
            </div>
          );
        })}
      </div>

      {plan?.warnings && plan.warnings.length > 0 && (
        <div className="lab-join-warnings" role="status">
          {plan.warnings.map((w) => (
            <p key={w} className="notice lab-note">
              <Icon name="alert" size={15} /> {w}
            </p>
          ))}
        </div>
      )}

      {/* SQL Query Builder & Live Result Preview */}
      <div className="lab-sql-box">
        <div className="lab-sql-head">
          <div className="lab-sql-tabs" role="tablist" aria-label="Pilih query SQL">
            <button
              type="button"
              role="tab"
              aria-selected={sqlTab === "training"}
              className={sqlTab === "training" ? "" : "button-secondary"}
              onClick={() => setSqlTab("training")}
            >
              Query Training (<code>join_sql</code>)
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={sqlTab === "inference"}
              className={sqlTab === "inference" ? "" : "button-secondary"}
              onClick={() => setSqlTab("inference")}
            >
              Query Monitoring / Inference (<code>tanpa tabel label</code>)
            </button>
          </div>
          {editable && (
            <div className="lab-join-actions">
              <button
                type="button"
                className="button-secondary"
                disabled={busy}
                onClick={() => askLlm.mutate()}
              >
                <Icon name="layers" size={15} />
                {askLlm.isPending ? "Meminta saran AI..." : "Bantu Buat SQL & Petakan (AI / LLM)"}
              </button>
              <button
                type="button"
                className="button-secondary"
                disabled={busy}
                onClick={() => applyVisualJoin.mutate()}
              >
                Reset ke Auto-Join
              </button>
              <button
                type="button"
                disabled={busy || !joinSqlText.trim()}
                onClick={() => runSqlMutation.mutate()}
              >
                <Icon name="activity" size={15} />
                {runSqlMutation.isPending ? "Menjalankan Query..." : "Jalankan Query"}
              </button>
            </div>
          )}
        </div>

        {sqlTab === "training" ? (
          <label className="lab-sql-label">
            <span className="small muted">
              Query SQL hasil generate otomatis (hanya <code>SELECT</code> / <code>WITH</code>; perintah DDL/DML seperti <code>DROP</code>/<code>DELETE</code>/<code>UPDATE</code> diblokir otomatis):
            </span>
            <textarea
              className="lab-sql-editor mono"
              rows={10}
              spellCheck={false}
              disabled={!editable || busy}
              value={joinSqlText}
              onChange={(event) => {
                setJoinSqlText(event.target.value);
                setPlanSource("manual_sql");
              }}
              aria-label="Editor SQL Penggabungan Tabel (join_sql)"
            />
          </label>
        ) : (
          <label className="lab-sql-label">
            <span className="small muted">
              Query <code>inference_sql</code> otomatis membuang JOIN ke tabel label fraud agar Monitoring multi-file berjalan identik tanpa kolom label (dapat disesuaikan bila perlu):
            </span>
            <textarea
              className="lab-sql-editor mono"
              rows={9}
              spellCheck={false}
              disabled={!editable || busy}
              value={inferenceSqlText}
              onChange={(event) => {
                setInferenceSqlText(event.target.value);
                setInfSqlEdited(true);
                setPlanSource("manual_sql");
              }}
              aria-label="Editor SQL Monitoring (inference_sql)"
            />
          </label>
        )}

        {statusMsg && <p className="lab-saved small" role="status">{statusMsg}</p>}
        {(runSqlMutation.error || applyVisualJoin.error || askLlm.error) && (
          <p className="error" role="alert">
            {errorMessage(runSqlMutation.error ?? applyVisualJoin.error ?? askLlm.error)}
          </p>
        )}

        <div className="lab-sql-preview">
          <div className="lab-sql-preview-head">
            <strong>Preview Tabel Hasil Gabungan</strong>
            <span className="small muted">
              Menampilkan {Math.min(8, dataset.preview.length)} dari {num(dataset.row_count)} baris · {dataset.columns.length} kolom
            </span>
          </div>
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>{dataset.columns.map((c) => <th key={c} className="mono">{c}</th>)}</tr>
              </thead>
              <tbody>
                {dataset.preview.slice(0, 8).map((row, i) => (
                  <tr key={i}>{dataset.columns.map((c) => <td key={c} className="mono">{row[c]}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Collapsible visual builder for UNION ALL + JOIN steps */}
      <details className="lab-preview lab-visual-join-details">
        <summary>Atur langkah UNION ALL &amp; JOIN secara visual ({unionTables.length} event · {steps.length} join)</summary>
        <div className="lab-join-editor">
          <div className="lab-join-toolbar">
            <label className="lab-join-base-pick">
              <span>Tabel utama (base table)</span>
              <select
                value={baseTable}
                disabled={!editable || busy}
                onChange={(event) => {
                  const nextBase = event.target.value;
                  setBaseTable(nextBase);
                  setUnionTables((prev) => [nextBase, ...prev.filter((t) => t !== nextBase)]);
                  setSteps((prev) => prev.filter((s) => s.right_table !== nextBase));
                  setPlanSource("manual");
                }}
              >
                {sources.map((s) => (
                  <option key={s.table_name} value={s.table_name}>
                    {s.table_name} ({num(s.row_count)} baris)
                  </option>
                ))}
              </select>
            </label>
            <div className="lab-union-picks">
              <span className="small muted">Gabung vertikal (<code>UNION ALL</code>) bersama tabel utama:</span>
              <div className="lab-union-checks">
                {sources
                  .filter((s) => s.table_name !== baseTable)
                  .map((s) => (
                    <label key={s.table_name} className="inline">
                      <input
                        type="checkbox"
                        checked={unionTables.includes(s.table_name)}
                        disabled={!editable || busy}
                        onChange={() => toggleUnionTable(s.table_name)}
                      />
                      <span className="mono small">{s.table_name}</span>
                    </label>
                  ))}
              </div>
            </div>
            {editable && (
              <button
                type="button"
                className="button-secondary"
                disabled={busy}
                onClick={() => applyVisualJoin.mutate()}
              >
                <Icon name="check" size={15} />
                Terapkan rencana visual &amp; generate SQL
              </button>
            )}
          </div>

          <div className="table-scroll">
            <table className="table lab-join-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Tabel Kiri</th>
                  <th>Key Kiri</th>
                  <th>Tipe</th>
                  <th>Tabel Kanan</th>
                  <th>Key Kanan</th>
                  <th>Tabel Label</th>
                  <th>Hasil / Validasi</th>
                  {editable && <th>Aksi</th>}
                </tr>
              </thead>
              <tbody>
                {steps.length === 0 ? (
                  <tr>
                    <td colSpan={editable ? 9 : 8} className="muted">
                      Tidak ada langkah JOIN tambahan (hanya tabel utama / UNION ALL).
                    </td>
                  </tr>
                ) : (
                  steps.map((st, idx) => {
                    const leftChoices = availableLeftTablesFor(idx);
                    const leftCols = colsByTable[st.left_table] ?? colsByTable[leftChoices[0]] ?? [];
                    const rightCols = colsByTable[st.right_table] ?? [];
                    const executed = plan?.steps?.[idx];
                    return (
                      <tr key={`${st.right_table}-${idx}`}>
                        <td className="mono">{idx + 1}</td>
                        <td>
                          <select
                            aria-label={`Tabel kiri langkah ${idx + 1}`}
                            value={leftChoices.includes(st.left_table) ? st.left_table : leftChoices[0]}
                            disabled={!editable}
                            onChange={(e) => {
                              const lt = e.target.value;
                              const nextCols = colsByTable[lt] ?? [];
                              setSteps((prev) =>
                                prev.map((item, i) =>
                                  i === idx ? { ...item, left_table: lt, left_key: nextCols[0] ?? item.left_key } : item,
                                ),
                              );
                              setPlanSource("manual");
                            }}
                          >
                            {leftChoices.map((t) => (
                              <option key={t} value={t}>{t}</option>
                            ))}
                          </select>
                        </td>
                        <td>
                          <select
                            aria-label={`Key kiri langkah ${idx + 1}`}
                            value={st.left_key}
                            disabled={!editable}
                            onChange={(e) => {
                              const lk = e.target.value;
                              setSteps((prev) => prev.map((item, i) => (i === idx ? { ...item, left_key: lk } : item)));
                              setPlanSource("manual");
                            }}
                          >
                            {leftCols.map((c) => (
                              <option key={c} value={c}>{c}</option>
                            ))}
                          </select>
                        </td>
                        <td>
                          <select
                            aria-label={`Tipe join langkah ${idx + 1}`}
                            value={st.join_type}
                            disabled={!editable}
                            onChange={(e) => {
                              const jt = e.target.value as "left" | "inner";
                              setSteps((prev) => prev.map((item, i) => (i === idx ? { ...item, join_type: jt } : item)));
                              setPlanSource("manual");
                            }}
                          >
                            <option value="left">LEFT</option>
                            <option value="inner">INNER</option>
                          </select>
                        </td>
                        <td className="mono"><strong>{st.right_table}</strong></td>
                        <td>
                          <select
                            aria-label={`Key kanan langkah ${idx + 1}`}
                            value={st.right_key}
                            disabled={!editable}
                            onChange={(e) => {
                              const rk = e.target.value;
                              setSteps((prev) => prev.map((item, i) => (i === idx ? { ...item, right_key: rk } : item)));
                              setPlanSource("manual");
                            }}
                          >
                            {rightCols.map((c) => (
                              <option key={c} value={c}>{c}</option>
                            ))}
                          </select>
                        </td>
                        <td>
                          <label className="inline lab-join-label-check">
                            <input
                              type="checkbox"
                              checked={st.is_label_table}
                              disabled={!editable}
                              onChange={(e) => {
                                const checked = e.target.checked;
                                setSteps((prev) =>
                                  prev.map((item, i) => (i === idx ? { ...item, is_label_table: checked } : item)),
                                );
                                setPlanSource("manual");
                              }}
                            />
                            <span className="small">Skip monitoring</span>
                          </label>
                        </td>
                        <td className="lab-join-meta-cell">
                          {executed && executed.right_table === st.right_table ? (
                            <div className="small">
                              <span className="mono">
                                {num(executed.rows_before)} → <strong>{num(executed.rows_after)}</strong> baris
                              </span>
                              {executed.match_rate != null && (
                                <span className="muted"> · match {pct(executed.match_rate, 0)}</span>
                              )}
                              {executed.estimated_cardinality && (
                                <span className={`badge ${executed.explosion_prevented ? "badge-amber" : ""}`}>
                                  {executed.estimated_cardinality.replace("_", "-")}
                                </span>
                              )}
                              {executed.warning && <div className="small warn">{executed.warning}</div>}
                            </div>
                          ) : (
                            <span className="small muted">Belum diterapkan</span>
                          )}
                        </td>
                        {editable && (
                          <td>
                            <button
                              type="button"
                              className="button-secondary lab-step-remove"
                              onClick={() => {
                                setSteps((prev) => prev.filter((_, i) => i !== idx));
                                setPlanSource("manual");
                              }}
                            >
                              Hapus
                            </button>
                          </td>
                        )}
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>

          {editable && unjoinedCandidates.length > 0 && (
            <div className="lab-unjoined-bar">
              <span className="small muted">Tabel belum digabungkan:</span>
              {unjoinedCandidates.map((u) => (
                <button
                  key={u.table_name}
                  type="button"
                  className="button-secondary"
                  onClick={() => addStepForTable(u.table_name)}
                >
                  + Gabungkan {u.table_name}
                </button>
              ))}
            </div>
          )}
        </div>
      </details>
    </section>
  );
}

// --- step 2: mapping -----------------------------------------------------------------------------

function initialMapping(dataset: LabDataset): LabMappingIn {
  if (dataset.mapping) return dataset.mapping;
  const s = dataset.suggestion;
  return {
    fields: { ...s.fields },
    label_column: s.label_column ?? "",
    positive_values: s.positive_values,
    negative_values: s.negative_values,
    category_column: s.category_column,
    date_format: s.date_format,
    default_currency: s.default_currency ?? null,
  };
}

function MappingStep({
  options,
  dataset,
  canWrite,
  externalLlmSuggestion,
}: {
  options: LabOptions;
  dataset: LabDataset;
  canWrite: boolean;
  externalLlmSuggestion?: LabLlmSuggestOut | null;
}) {
  const queryClient = useQueryClient();
  const mappingLocked = dataset.evaluation?.state !== "UNCONFIGURED";
  const editable = canWrite && !mappingLocked;
  const [form, setForm] = useState<LabMappingIn>(() => initialMapping(dataset));
  const [positiveText, setPositiveText] = useState(() => dataset.mapping?.positive_values.join(", ") ?? "");
  const [negativeText, setNegativeText] = useState(() => dataset.mapping?.negative_values?.join(", ") ?? "");
  const [llmResult, setLlmResult] = useState<LabLlmSuggestOut | null>(null);

  useEffect(() => {
    setForm(initialMapping(dataset));
    setPositiveText(dataset.mapping?.positive_values.join(", ") ?? "");
    setNegativeText(dataset.mapping?.negative_values?.join(", ") ?? "");
    setLlmResult(null);
    // Refresh the form when its source or immutable contract changes, not on every refetch.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dataset.id, dataset.file_sha256, dataset.evaluation?.protocol_id]);

  function applySuggestionResult(resp: LabLlmSuggestOut) {
    setLlmResult(resp);
    const m = resp.mapping;
    setForm({
      fields: { ...m.fields },
      label_column: m.label_column ?? "",
      positive_values: m.positive_values ?? [],
      negative_values: m.negative_values ?? [],
      category_column: m.category_column ?? null,
      date_format: m.date_format ?? "iso",
      default_currency: m.default_currency ?? null,
    });
    setPositiveText((m.positive_values ?? []).join(", "));
    setNegativeText((m.negative_values ?? []).join(", "));
  }

  useEffect(() => {
    if (externalLlmSuggestion && externalLlmSuggestion.dataset_id === dataset.id) {
      applySuggestionResult(externalLlmSuggestion);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [externalLlmSuggestion]);

  const llmSuggest = useMutation({
    mutationFn: () => suggestLabWithLlm(dataset.id),
    onSuccess: (resp) => applySuggestionResult(resp),
  });

  const save = useMutation({
    mutationFn: (mapping: LabMappingIn) => saveLabMapping(dataset.id, mapping),
    onSuccess: (updated) => {
      queryClient.setQueryData(["lab-dataset", updated.id], updated);
      void queryClient.invalidateQueries({ queryKey: ["lab-datasets"] });
      void queryClient.invalidateQueries({ queryKey: ["lab-eda", updated.id] });
    },
  });
  const lowCardinality = llmResult?.mapping.low_cardinality ?? dataset.suggestion.low_cardinality;
  const labelValues = form.label_column ? lowCardinality[form.label_column] : undefined;
  const reserved = new Set([form.label_column, form.category_column ?? ""].filter(Boolean));
  const validation = dataset.validation;
  const legacyLabels = mappingLocked && form.negative_values == null;

  function setField(key: string, column: string) {
    setForm((current) => ({ ...current, fields: { ...current.fields, [key]: column || null } }));
  }

  function setLabel(column: string) {
    const values = dataset.suggestion.low_cardinality[column] ?? [];
    const positives = values.filter((v) => POSITIVE_DEFAULTS.has(v.trim().toLowerCase()));
    setPositiveText("");
    setNegativeText("");
    setForm((current) => ({
      ...current,
      label_column: column,
      positive_values: positives,
      negative_values: binaryNegatives(values, positives),
      fields: Object.fromEntries(Object.entries(current.fields).filter(([, c]) => c !== column)),
    }));
  }

  function submit() {
    const positives = labelValues
      ? form.positive_values
      : positiveText.split(",").map((v) => v.trim()).filter(Boolean);
    save.mutate({
      ...form,
      positive_values: positives,
      negative_values: labelValues
        ? form.negative_values ?? binaryNegatives(labelValues, positives)
        : negativeText.split(",").map((v) => v.trim()).filter(Boolean),
      category_column: form.category_column || null,
      default_currency: form.default_currency?.trim() ? form.default_currency.trim().toUpperCase() : null,
    });
  }

  function fieldInput(field: LabOptions["fields"][number]) {
    const aiReason = llmResult?.field_reasons?.[field.key];
    return <label key={field.key} className="lab-mapping-row">
      <span>
        {field.label}{field.required && <em className="lab-required"> wajib</em>}
        {(field.help || FIELD_NOTES[field.key]) && <small>{field.help || FIELD_NOTES[field.key]}</small>}
        {aiReason && <small className="lab-field-reason">{aiReason}</small>}
      </span>
      <select value={form.fields[field.key] ?? NONE} onChange={(event) => setField(field.key, event.target.value)} disabled={!editable}>
        <option value={NONE}>— tidak ada —</option>
        {dataset.columns.filter((c) => !reserved.has(c)).map((c) => <option key={c} value={c}>{c}</option>)}
      </select>
    </label>;
  }

  return (
    <section className="card lab-section" aria-labelledby="lab-step-2">
      <div className="section-head">
        <div>
          <span className="section-kicker">LANGKAH 2</span>
          <h2 id="lab-step-2">Bantu sistem mengenali isi kolom</h2>
          <p>Untuk <strong>{dataset.name}</strong>, pilih kolom yang berisi rekening, waktu, dan nominal. Lalu tentukan kolom hasil review sebagai jawaban acuan.</p>
        </div>
        <div className="lab-step2-head-right">
          <span className="badge badge-blue">{num(dataset.row_count)} baris · {dataset.columns.length} kolom</span>
          {editable && (
            <button
              type="button"
              className="button-secondary"
              disabled={llmSuggest.isPending}
              onClick={() => llmSuggest.mutate()}
            >
              <Icon name="scan" size={15} />
              {llmSuggest.isPending ? "Menganalisis kolom..." : "Bantu Petakan dengan AI (LLM)"}
            </button>
          )}
        </div>
      </div>

      {llmSuggest.error && <p className="error" role="alert">{errorMessage(llmSuggest.error)}</p>}
      {llmResult && (
        <div className={`lab-llm-banner ${llmResult.source === "llm" ? "is-ai" : "is-heuristic"}`} role="status">
          <div className="lab-llm-banner-head">
            <span className={`badge ${llmResult.source === "llm" ? "badge-green" : "badge-blue"}`}>
              {llmResult.source === "llm" ? `Sumber: AI (LLM · ${llmResult.model_id})` : "Sumber: Heuristik Deterministik"}
            </span>
            {llmResult.sample_rows_sent > 0 && (
              <span className="small muted">Privasi aman: hanya metadata + {llmResult.sample_rows_sent} baris sampel</span>
            )}
          </div>
          <p className="small">{llmResult.summary}</p>
          {llmResult.fallback_reason && <p className="small muted">{llmResult.fallback_reason}</p>}
          <p className="small muted">Semua hasil usulan tetap dapat Anda periksa dan ubah manual sebelum menekan "Periksa kecocokan kolom".</p>
        </div>
      )}

      {mappingLocked && <p className="notice lab-note">Susunan kolom sudah dikunci saat percobaan dimulai agar hasil dapat ditelusuri. Pemeriksaan data baru memakai susunan yang tersimpan pada model.</p>}

      <details className="lab-preview">
        <summary>Pratinjau 8 baris pertama</summary>
        <div className="table-scroll">
          <table className="table">
            <thead>
              <tr>{dataset.columns.map((c) => <th key={c}>{c}</th>)}</tr>
            </thead>
            <tbody>
              {dataset.preview.map((row, i) => (
                <tr key={i}>{dataset.columns.map((c) => <td key={c} className="mono">{row[c]}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>

      <div className="lab-mapping-layout">
        <div className="lab-mapping">
          <h3>Isi transaksi</h3>
          {options.fields.filter((field) => field.required || field.key === "transaction_ref").map(fieldInput)}
          <details className="lab-optional-fields">
            <summary>Informasi tambahan dalam file</summary>
            <p className="small muted">Cocokkan jika tersedia, misalnya arah dana, mata uang, perangkat, atau merchant. Keterangan setiap kolom menjelaskan apa yang dilakukan bila datanya tidak tersedia.</p>
            {options.fields.filter((field) => !field.required && field.key !== "transaction_ref").map(fieldInput)}
          </details>
        </div>
        <div className="lab-mapping lab-mapping-side">
          <h3>Jawaban dari hasil review</h3>
          <p className="muted">Label adalah penilaian acuan yang sudah diberikan reviewer, bukan kesimpulan baru dari aplikasi.</p>
          <label>
            Kolom hasil review (label)
            <select value={form.label_column} onChange={(event) => setLabel(event.target.value)} disabled={!editable}>
              <option value={NONE}>— pilih kolom label —</option>
              {dataset.columns.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
          {form.label_column && (
            <fieldset className="lab-positive">
              <legend>Arti jawaban dalam file</legend>
              <p className="muted" id="lab-label-help">Positif berarti masuk kategori target sesuai review; normal berarti label negatif menurut review. Label kosong tidak digunakan sebagai jawaban pelatihan. Kasus yang belum diputuskan jangan dimasukkan sebagai normal.</p>
              {legacyLabels && <p className="notice lab-note">Susunan kolom ini tidak menyimpan nilai negatif secara eksplisit. Susunan dan hasil percobaan tetap dikunci.</p>}
              {labelValues ? (
                labelValues.map((value) => (
                  <label key={value} className="inline">
                    <span className="mono">{value === "" ? "(kosong)" : value}</span>
                    <select
                      aria-label={`Arti label ${value || "kosong"}`}
                      aria-describedby="lab-label-help"
                      value={!value.trim() ? "" : form.positive_values.includes(value) ? "positive"
                        : (form.negative_values ?? binaryNegatives(labelValues, form.positive_values)).includes(value) ? "negative" : ""}
                      disabled={!editable || !value.trim()}
                      onChange={(event) => {
                        const kind = event.target.value;
                        setForm((current) => ({
                          ...current,
                          positive_values: [...current.positive_values.filter((v) => v !== value), ...(kind === "positive" ? [value] : [])],
                          negative_values: [...(current.negative_values ?? binaryNegatives(labelValues, current.positive_values)).filter((v) => v !== value), ...(kind === "negative" ? [value] : [])],
                        }));
                      }}
                    >
                      <option value="">{value.trim() ? "— belum dipetakan —" : "Tidak dipakai"}</option>
                      <option value="positive">Positif menurut review</option>
                      <option value="negative">Normal menurut review</option>
                    </select>
                  </label>
                ))
              ) : (
                <>
                  <label>Nilai positif, pisahkan dengan koma
                    <input value={positiveText} onChange={(event) => setPositiveText(event.target.value)} disabled={!editable} aria-describedby="lab-label-help" />
                  </label>
                  <label>Nilai normal, pisahkan dengan koma
                    <input value={negativeText} onChange={(event) => setNegativeText(event.target.value)} disabled={!editable} aria-describedby="lab-label-help" />
                  </label>
                </>
              )}
            </fieldset>
          )}
          <label>
            Jenis kasus / pola <small className="muted">Opsional. Hanya untuk membandingkan hasil tiap jenis kasus, bukan sebagai masukan model.</small>
            <select
              value={form.category_column ?? NONE}
              onChange={(event) => setForm((current) => ({ ...current, category_column: event.target.value || null }))}
              disabled={!editable}
            >
              <option value={NONE}>— tidak ada —</option>
              {dataset.columns.filter((c) => c !== form.label_column).map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
          <label>
            Format tanggal
            <select
              value={form.date_format}
              onChange={(event) => setForm((current) => ({ ...current, date_format: event.target.value as "iso" | "month_first" }))}
              disabled={!editable}
            >
              <option value="iso">ISO · 2026-04-01 13:45:00</option>
              <option value="month_first">Bulan dulu · 04/01/2026</option>
            </select>
          </label>
          <label>
            Mata uang jika tidak ada di file <small className="muted">Contoh IDR untuk rupiah. Nominal tidak dikonversi ke mata uang lain.</small>
            <input
              value={form.default_currency ?? ""}
              maxLength={3}
              placeholder="mis. IDR atau USD"
              onChange={(event) => setForm((current) => ({ ...current, default_currency: event.target.value }))}
              disabled={!editable}
            />
          </label>
          {editable && (
            <button type="button" onClick={submit} disabled={save.isPending || !form.label_column}>
              <Icon name="scan" size={16} />
              {save.isPending ? "Memeriksa isi kolom..." : "Periksa kecocokan kolom"}
            </button>
          )}
          {save.error && <p className="error" role="alert">{errorMessage(save.error)}</p>}
        </div>
      </div>

      {validation && (
        <div className="lab-validation" role="status">
          <div className="lab-tiles">
            <div className="lab-tile">
              <span>Baris dapat dipakai</span>
              <strong>{num(validation.usable_rows)}</strong>
              <small>dari {num(validation.total_rows)} baris file</small>
            </div>
            <div className="lab-tile">
              <span>Positif menurut review</span>
              <strong>{num(validation.positives)}</strong>
              <small>{pct(validation.positive_rate, 2)} dari baris dipakai</small>
            </div>
            <div className="lab-tile">
              <span>Perlu diperbaiki</span>
              <strong>{num(validation.quarantined)}</strong>
              <small>baris dipisahkan agar kesalahannya dapat diperiksa</small>
            </div>
            <div className="lab-tile">
              <span>Periode data</span>
              <strong className="lab-tile-small">{dateOnly(validation.date_from)} – {dateOnly(validation.date_to)}</strong>
              <small>{num(validation.accounts)} akun · {validation.currency}</small>
            </div>
          </div>
          {validation.quarantine_reasons.length > 0 && (
            <details>
              <summary>Kenapa ada baris yang dipisahkan?</summary>
              <ul className="lab-reasons">
                {validation.quarantine_reasons.map((r) => (
                  <li key={r.reason}><span className="mono">{r.reason}</span> <strong>{num(r.rows)}</strong></li>
                ))}
              </ul>
            </details>
          )}
          {validation.category_counts && (
            <p className="small muted">
              Positif per jenis kasus: {Object.entries(validation.category_counts).map(([k, v]) => `${categoryName(k)} ${num(v)}`).join(" · ")}
            </p>
          )}
          {validation.notes.map((note) => <p key={note} className="notice lab-note">{note}</p>)}
          <p className={validation.ready ? "ok small" : "warn small"}>
            {validation.ready ? "Pemeriksaan awal data selesai. Lanjutkan ke langkah 3 untuk mempelajari pola; ini belum menilai kualitas deteksi." : "Contoh belum memenuhi syarat pelatihan. Periksa catatan di atas sebelum melanjutkan."}
          </p>
        </div>
      )}
    </section>
  );
}

// --- step 2b: interactive EDA & data cleansing ---------------------------------------------------

function EdaCleansingPanel({ dataset, canWrite }: { dataset: LabDataset; canWrite: boolean }) {
  const queryClient = useQueryClient();
  const locked = dataset.evaluation?.state !== "UNCONFIGURED";
  const editable = canWrite && !locked;
  const edaQuery = useQuery({
    queryKey: ["lab-eda", dataset.id],
    queryFn: () => fetchLabEda(dataset.id),
  });
  const [dropDuplicates, setDropDuplicates] = useState(Boolean(dataset.cleansing_config?.drop_duplicates));
  const [actions, setActions] = useState<Record<string, LabCleansingAction>>(
    () => ({ ...(dataset.cleansing_config?.column_actions ?? {}) }),
  );
  const [lastReport, setLastReport] = useState<LabCleansingReport | null>(null);

  useEffect(() => {
    setDropDuplicates(Boolean(dataset.cleansing_config?.drop_duplicates));
    setActions({ ...(dataset.cleansing_config?.column_actions ?? {}) });
  }, [dataset.id, dataset.cleansing_config]);

  useEffect(() => {
    setLastReport(null);
  }, [dataset.id]);

  const apply = useMutation({
    mutationFn: () =>
      saveLabCleansing(dataset.id, {
        drop_duplicates: dropDuplicates,
        column_actions: actions,
      }),
    onSuccess: (resp) => {
      setLastReport(resp.cleansing_report);
      queryClient.setQueryData(["lab-dataset", resp.dataset.id], resp.dataset);
      queryClient.setQueryData(["lab-eda", resp.dataset.id], {
        dataset_id: resp.dataset.id,
        dataset_name: resp.dataset.name,
        context_type: resp.dataset.context_type ?? "FRAUD",
        cleansing_config: resp.dataset.cleansing_config ?? null,
        eda: resp.eda,
      });
      void queryClient.invalidateQueries({ queryKey: ["lab-datasets"] });
    },
  });

  const eda = edaQuery.data?.eda;

  function applyAllRecommendations() {
    if (!eda) return;
    const next: Record<string, LabCleansingAction> = {};
    eda.columns.forEach((col) => {
      if (col.recommended_action && col.recommended_action !== "none") {
        next[col.column] = col.recommended_action;
      }
    });
    setDropDuplicates(eda.duplicate_rows > 0);
    setActions(next);
  }

  function missingBarClass(missingPct: number): string {
    if (missingPct >= 10) return "is-high";
    if (missingPct > 0) return "is-med";
    return "is-low";
  }

  return (
    <section className="card lab-section" id="lab-step-eda" aria-labelledby="lab-eda-title">
      <div className="section-head">
        <div>
          <span className="section-kicker">LANGKAH 2B · EDA &amp; DATA CLEANSING</span>
          <h2 id="lab-eda-title">Profil kualitas data &amp; pembersihan interaktif</h2>
          <p>
            Periksa nilai kosong (<em>missing values</em>), duplikat, distribusi kolom, dan tingkat ketidakseimbangan kelas pada{" "}
            <strong>{dataset.name}</strong>. Konfigurasi cleansing yang disimpan otomatis di-replay secara identik saat Monitoring (tanpa kolom label).
          </p>
        </div>
        {dataset.cleansing_config && (
          <span className="badge badge-green">Cleansing tersimpan</span>
        )}
      </div>

      {locked && (
        <p className="notice lab-note">
          Konfigurasi cleansing dikunci setelah pelatihan dimulai agar konsisten dengan model yang dilatih.
        </p>
      )}
      {edaQuery.isPending && <p className="loading-text" role="status">Memuat profil EDA dataset...</p>}
      {edaQuery.error && <p className="error" role="alert">{errorMessage(edaQuery.error)}</p>}

      {eda && (
        <>
          <div className="lab-tiles">
            <div className="lab-tile">
              <span>Total observasi</span>
              <strong>{num(eda.total_rows)}</strong>
              <small>{eda.total_columns} kolom sumber</small>
            </div>
            <div className="lab-tile">
              <span>Baris duplikat</span>
              <strong>{num(eda.duplicate_rows)}</strong>
              <small>{eda.duplicate_ref_rows > 0 ? `${num(eda.duplicate_ref_rows)} ID transaksi ganda` : "tidak ada duplikat ID"}</small>
            </div>
            <div className="lab-tile">
              <span>Sel kosong (Missing)</span>
              <strong>{pct(eda.missing_cells_pct / 100, 2)}</strong>
              <small>{num(eda.total_missing_cells)} sel pada {eda.columns_with_missing} kolom</small>
            </div>
            <div className="lab-tile">
              <span>Imbalanced Data (Readiness)</span>
              <strong className="lab-tile-small">
                {eda.imbalance ? eda.imbalance.severity_label : "Petakan label dulu"}
              </strong>
              <small>
                {eda.imbalance
                  ? `Rasio ${eda.imbalance.ratio_label} · Saran: ${IMBALANCE_LABELS[eda.imbalance.recommended_strategy] ?? eda.imbalance.recommended_strategy}`
                  : "Profil readiness muncul setelah pemetaan"}
              </small>
            </div>
          </div>

          <div className="lab-cleanse-toolbar">
            <label className="inline lab-dup-check">
              <input
                type="checkbox"
                checked={dropDuplicates}
                disabled={!editable || apply.isPending}
                onChange={(event) => setDropDuplicates(event.target.checked)}
              />
              <span>
                Hapus baris duplikat (<code>drop_duplicates</code>)
                {eda.duplicate_rows > 0 && <strong className="lab-dup-count"> · {num(eda.duplicate_rows)} terdeteksi</strong>}
              </span>
            </label>
            {editable && (
              <div className="lab-cleanse-buttons">
                <button type="button" className="button-secondary" disabled={apply.isPending} onClick={applyAllRecommendations}>
                  Terapkan semua rekomendasi
                </button>
                <button type="button" disabled={apply.isPending} onClick={() => apply.mutate()}>
                  <Icon name="check" size={15} />
                  {apply.isPending ? "Menyimpan cleansing..." : "Simpan konfigurasi cleansing"}
                </button>
              </div>
            )}
          </div>

          {apply.error && <p className="error" role="alert">{errorMessage(apply.error)}</p>}
          {lastReport && (
            <div className="lab-saved lab-cleanse-result" role="status">
              <p>
                <strong>Konfigurasi cleansing tersimpan.</strong>{" "}
                Baris: {num(lastReport.rows_before)} → <strong>{num(lastReport.rows_after)}</strong> ·{" "}
                Duplikat dihapus: <strong>{num(lastReport.duplicates_removed)}</strong> ·{" "}
                Baris kosong dihapus: <strong>{num(lastReport.rows_dropped_missing)}</strong> ·{" "}
                Sel diimputasi: <strong>{num(lastReport.cells_imputed)}</strong>.
              </p>
              {Object.keys(lastReport.fitted_values).length > 0 && (
                <p className="small muted">
                  Nilai imputasi dibekukan untuk Monitoring:{" "}
                  {Object.entries(lastReport.fitted_values).map(([col, val]) => `${col}=${val}`).join(" · ")}
                </p>
              )}
            </div>
          )}

          <div className="table-scroll">
            <table className="table lab-eda-table">
              <thead>
                <tr>
                  <th>Kolom</th>
                  <th>Tipe</th>
                  <th>Missing (%)</th>
                  <th className="num">Unik</th>
                  <th>Statistik / Distribusi</th>
                  <th>Rekomendasi</th>
                  <th>Aksi Cleansing</th>
                </tr>
              </thead>
              <tbody>
                {eda.columns.map((col) => {
                  const chosen = actions[col.column] ?? "none";
                  const canNumericImpute = col.inferred_dtype === "numeric";
                  return (
                    <tr key={col.column}>
                      <td>
                        <strong className="mono">{col.column}</strong>
                        {col.mapped_field && <span className="lab-part-pill lab-part-val">{col.mapped_field}</span>}
                      </td>
                      <td><span className="small">{DTYPE_LABELS[col.inferred_dtype]}</span></td>
                      <td className="lab-missing-cell">
                        <div className="lab-missing-wrap">
                          <span className="mono small">{num(col.missing_count)} ({col.missing_pct.toLocaleString("id-ID", { maximumFractionDigits: 1 })}%)</span>
                          <span className="lab-missing-bar" aria-hidden="true">
                            <span
                              className={`lab-missing-fill ${missingBarClass(col.missing_pct)}`}
                              style={{ width: `${Math.min(100, col.missing_pct)}%` }}
                            />
                          </span>
                        </div>
                      </td>
                      <td className="num mono">
                        {num(col.unique_count)}
                        <small className="lab-category-code">{pct(col.cardinality_ratio, 0)}</small>
                      </td>
                      <td className="lab-eda-stats">
                        {col.numeric_stats ? (
                          <div className="small mono">
                            min {num(col.numeric_stats.min, 1)} · med {num(col.numeric_stats.median, 1)} · mean {num(col.numeric_stats.mean, 1)} · max {num(col.numeric_stats.max, 1)} · std {num(col.numeric_stats.std, 1)}
                          </div>
                        ) : col.top_values.length > 0 ? (
                          <div className="lab-eda-chips">
                            {col.top_values.slice(0, 3).map((item) => (
                              <span key={item.value} className="lab-eda-chip">
                                {item.value} <small>({item.pct.toLocaleString("id-ID", { maximumFractionDigits: 1 })}%)</small>
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span className="small muted">–</span>
                        )}
                      </td>
                      <td className="lab-eda-rec">
                        <span className={`badge ${col.recommended_action === "none" ? "" : "badge-amber"}`}>
                          {CLEANSING_ACTION_LABELS[col.recommended_action]}
                        </span>
                        <small className="muted">{col.recommendation_reason}</small>
                      </td>
                      <td>
                        <select
                          aria-label={`Aksi cleansing untuk kolom ${col.column}`}
                          value={chosen}
                          disabled={!editable || apply.isPending}
                          onChange={(event) => {
                            const val = event.target.value as LabCleansingAction;
                            setActions((curr) => ({ ...curr, [col.column]: val }));
                          }}
                        >
                          <option value="none">Biarkan (none)</option>
                          {canNumericImpute && <option value="median">Imputasi Median</option>}
                          {canNumericImpute && <option value="mean">Imputasi Mean</option>}
                          <option value="mode">Imputasi Modus</option>
                          <option value="UNKNOWN">Isi 'UNKNOWN'</option>
                          <option value="drop_rows">Hapus Baris (drop_rows)</option>
                        </select>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

// --- step 3: features & models -------------------------------------------------------------------

function TrainingStep({
  options,
  dataset,
  canWrite,
  onTrained,
}: {
  options: LabOptions;
  dataset: LabDataset;
  canWrite: boolean;
  onTrained: (run: LabRun) => void;
}) {
  const queryClient = useQueryClient();
  const [contextType, setContextType] = useState<LabContextType>(() => dataset.context_type ?? "FRAUD");
  const contextFeatureGroups = useMemo(
    () => options.feature_groups_by_context?.[contextType] ?? options.feature_groups,
    [options.feature_groups, options.feature_groups_by_context, contextType],
  );
  const recommendation = dataset.feature_recommendations?.[contextType];
  const [groups, setGroups] = useState<string[]>(() => {
    const rec = dataset.feature_recommendations?.[dataset.context_type ?? "FRAUD"]?.recommended_groups;
    if (rec?.length) return rec;
    const avail = options.feature_groups_by_context?.[dataset.context_type ?? "FRAUD"] ?? options.feature_groups;
    return avail.filter((g) => g.default).map((g) => g.key);
  });
  const [models, setModels] = useState<string[]>(() => options.models.filter((m) => m.default).map((m) => m.key));
  const [trainShare, setTrainShare] = useState(dataset.evaluation?.train_share ?? 0.7);
  const [categoricalEncoding, setCategoricalEncoding] = useState<LabCategoricalEncoding>(
    () => (options.categorical_encodings?.find((x) => x.default)?.key as LabCategoricalEncoding) ?? "frequency",
  );
  const [scaler, setScaler] = useState<LabScaler>(
    () => (options.scalers?.find((x) => x.default)?.key as LabScaler) ?? "standard",
  );
  const [imbalanceStrategy, setImbalanceStrategy] = useState<LabImbalanceStrategy>(
    () =>
      dataset.imbalance?.recommended_strategy ??
      ((options.imbalance_strategies?.find((x) => x.default)?.key as LabImbalanceStrategy) ?? "class_weight"),
  );
  const closed = ["REVEALED", "LEGACY_EXPOSED"].includes(dataset.evaluation?.state ?? "");
  const editable = canWrite && !closed;

  useEffect(() => {
    setContextType(dataset.context_type ?? "FRAUD");
  }, [dataset.id, dataset.context_type]);

  useEffect(() => {
    if (dataset.evaluation?.train_share != null) setTrainShare(dataset.evaluation.train_share);
  }, [dataset.id, dataset.evaluation?.train_share]);

  useEffect(() => {
    if (dataset.imbalance?.recommended_strategy) {
      setImbalanceStrategy(dataset.imbalance.recommended_strategy);
    }
  }, [dataset.id, dataset.imbalance?.recommended_strategy]);

  useEffect(() => {
    const rec = dataset.feature_recommendations?.[contextType]?.recommended_groups;
    const valid = new Set(contextFeatureGroups.map((g) => g.key));
    if (rec?.length) {
      setGroups(rec.filter((k) => valid.has(k)));
    } else {
      setGroups(contextFeatureGroups.filter((g) => g.default).map((g) => g.key));
    }
  }, [dataset.id, contextType, contextFeatureGroups, dataset.feature_recommendations]);

  const train = useMutation({
    mutationFn: () =>
      trainLabModels(dataset.id, {
        feature_groups: groups,
        models,
        train_share: trainShare,
        categorical_encoding: categoricalEncoding,
        scaler,
        imbalance_strategy: imbalanceStrategy,
        context_type: contextType,
      }),
    onSuccess: (run) => {
      queryClient.setQueryData(["lab-run", run.id], run);
      void queryClient.invalidateQueries({ queryKey: ["lab-dataset", dataset.id] });
      void queryClient.invalidateQueries({ queryKey: ["lab-datasets"] });
      onTrained(run);
    },
  });
  const rest = (1 - trainShare) / 2;
  const contextSpecs = options.context_types?.length
    ? options.context_types
    : [
        {
          key: "FRAUD" as const,
          label: "Fraud (Per Transaksi)",
          unit_label: "1 baris = 1 transaksi",
          summary: "Mendeteksi anomali cepat seperti ATO, velocity 1–24 jam, dan perangkat/IP baru.",
          focus_typologies: ["ATO", "High Velocity (P04)", "Dormant (P05)"],
          default: true,
        },
        {
          key: "AML" as const,
          label: "Money Laundering / AML (Per Akun-Minggu)",
          unit_label: "1 baris = 1 rekening × 1 minggu kalender",
          summary: "Mengagregasi transaksi mingguan per rekening untuk structuring, pass-through, dan lawan transaksi.",
          focus_typologies: ["Structuring (P02)", "Pass-Through (P03)", "Volume Mingguan (P07)"],
          default: false,
        },
      ];
  const encodingOptions = options.categorical_encodings?.length
    ? options.categorical_encodings
    : [
        { key: "frequency", label: "Frequency Encoding", description: "Proporsi kemunculan kategori pada data Training.", default: true },
        { key: "one_hot", label: "One-Hot Encoding", description: "Kolom biner 0/1 per kategori utama Training.", default: false },
      ];
  const scalerOptions = options.scalers?.length
    ? options.scalers
    : [
        { key: "standard", label: "StandardScaler (Z-Score)", description: "Mean 0, standar deviasi 1 dari data Training.", default: true },
        { key: "robust", label: "RobustScaler (Median & IQR)", description: "Median dan IQR dari Training; tahan outlier.", default: false },
        { key: "minmax", label: "MinMaxScaler (0–1)", description: "Rentang 0 hingga 1 dari nilai Training.", default: false },
        { key: "none", label: "Tanpa Scaling (None)", description: "Nilai numerik asli tanpa transformasi skala.", default: false },
      ];
  const imbalanceOptions = options.imbalance_strategies?.length
    ? options.imbalance_strategies
    : [
        { key: "class_weight", label: "Class Weight (Balanced)", description: "Bobot penalti seimbang untuk kelas minoritas.", default: true },
        { key: "smote", label: "SMOTE (Oversampling)", description: "Sintesis sampel minoritas berbasis k-NN di Training.", default: false },
        { key: "undersampling", label: "Random Undersampling", description: "Kurangi sampel mayoritas di Training agar 1:1.", default: false },
        { key: "none", label: "Tanpa Penanganan (None)", description: "Gunakan distribusi kelas asli (baseline).", default: false },
      ];
  const selectedEncoding = encodingOptions.find((o) => o.key === categoricalEncoding);
  const selectedScaler = scalerOptions.find((o) => o.key === scaler);
  const imbalance = dataset.imbalance;

  function toggle(list: string[], key: string, on: boolean): string[] {
    return on ? [...list, key] : list.filter((k) => k !== key);
  }

  return (
    <section className="card lab-section" aria-labelledby="lab-step-3">
      <div className="section-head">
        <div>
          <span className="section-kicker">LANGKAH 3</span>
          <h2 id="lab-step-3">Pilih konteks deteksi, fitur, preprocessing &amp; model</h2>
          <p>Tentukan apakah model mempelajari pola <strong>Fraud (per transaksi)</strong> atau <strong>Money Laundering / AML (per akun-minggu)</strong>, lalu sesuaikan fitur, preprocessing, dan penanganan imbalanced data.</p>
        </div>
      </div>
      {dataset.evaluation?.state === "SEALED" && <p className="notice lab-note">Urutan periode dan susunan kolom sudah dikunci. Anda masih dapat membandingkan konteks, fitur, preprocessing, dan model sampai satu pilihan akhir disimpan.</p>}

      <div className="lab-context-section">
        <h3>Konteks Deteksi: Fraud vs. Money Laundering (AML)</h3>
        <div className="lab-context-grid" role="radiogroup" aria-label="Pilih konteks deteksi Fraud atau AML">
          {contextSpecs.map((spec) => {
            const active = contextType === spec.key;
            return (
              <button
                key={spec.key}
                type="button"
                role="radio"
                aria-checked={active}
                disabled={!editable || train.isPending}
                className={`lab-context-card ${active ? "is-active" : ""}`}
                onClick={() => setContextType(spec.key)}
              >
                <div className="lab-context-card-head">
                  <strong>{spec.label}</strong>
                  <span className={`badge ${active ? "badge-blue" : ""}`}>{spec.unit_label}</span>
                </div>
                <p className="small">{spec.summary}</p>
                <div className="lab-context-tags">
                  {spec.focus_typologies.map((tag) => (
                    <span key={tag} className="lab-eda-chip">{tag}</span>
                  ))}
                </div>
              </button>
            );
          })}
        </div>
        {recommendation && (
          <div className="lab-rec-box" role="status">
            <div>
              <strong>Rekomendasi fitur otomatis ({CONTEXT_LABELS[contextType]})</strong>
              <p className="small muted">{recommendation.summary}</p>
              <p className="small">
                Direkomendasikan ({recommendation.recommended_groups.length} grup):{" "}
                <strong>
                  {recommendation.recommended_groups
                    .map((k) => contextFeatureGroups.find((g) => g.key === k)?.label ?? k)
                    .join(" · ")}
                </strong>
              </p>
              {recommendation.unavailable_groups.length > 0 && (
                <p className="small muted">
                  Kolom belum lengkap pada dataset ini:{" "}
                  {recommendation.unavailable_groups
                    .map((k) => contextFeatureGroups.find((g) => g.key === k)?.label ?? k)
                    .join(", ")}
                </p>
              )}
            </div>
            {editable && (
              <button
                type="button"
                className="button-secondary"
                disabled={train.isPending}
                onClick={() => setGroups(recommendation.recommended_groups)}
              >
                Pakai rekomendasi otomatis
              </button>
            )}
          </div>
        )}
      </div>

      <div className="lab-config">
        <details className="lab-config-details" open>
          <summary><span><strong>Kelompok fitur ({CONTEXT_LABELS[contextType]})</strong><small>{groups.length} dari {contextFeatureGroups.length} grup dipilih · klik untuk tutup/buka</small></span><Icon name="chevron" size={17} /></summary>
        <fieldset className="lab-checks">
          <legend>Kelompok indikator ({contextType})</legend>
          {contextFeatureGroups.map((group) => {
            const isRec = recommendation?.recommended_groups.includes(group.key);
            const isUnavail = recommendation?.unavailable_groups.includes(group.key);
            const reason = recommendation?.reasons[group.key];
            return (
              <label key={group.key} className={`lab-check ${groups.includes(group.key) ? "is-on" : ""}`}>
                <input
                  type="checkbox"
                  checked={groups.includes(group.key)}
                  disabled={!editable || train.isPending}
                  onChange={(event) => setGroups((current) => toggle(current, group.key, event.target.checked))}
                />
                <span>
                  <strong>
                    {group.label}
                    {isRec && <span className="badge badge-blue lab-rec-badge">Direkomendasikan</span>}
                    {isUnavail && <span className="badge lab-rec-badge">Kolom terbatas</span>}
                  </strong>
                  <small>{GROUP_HELP[group.key] ?? group.description}</small>
                  {reason && <small className="lab-feature-reason">{reason}</small>}
                </span>
              </label>
            );
          })}
        </fieldset>
        </details>
        <div className="lab-config-side">
          <fieldset className="lab-checks">
            <legend>Pendekatan yang akan dibandingkan</legend>
            {options.models.map((model) => (
              <label key={model.key} className={`lab-check ${models.includes(model.key) ? "is-on" : ""}`}>
                <input
                  type="checkbox"
                  checked={models.includes(model.key)}
                  disabled={!editable || train.isPending}
                  onChange={(event) => setModels((current) => toggle(current, model.key, event.target.checked))}
                />
                <span>
                  <strong>
                    {model.name} <span className={`lab-kind lab-kind-${model.kind}`}>{kindLabel(model.kind)}</span>
                  </strong>
                  <small>{MODEL_HELP[model.key] ?? model.description}</small>
                </span>
              </label>
            ))}
          </fieldset>
          <label className="lab-share">
            Porsi data Training: {pct(trainShare, 0)} (Validation {pct(rest, 0)} · Testing {pct(rest, 0)})
            <input
              type="range"
              min={0.5}
              max={0.8}
              step={0.05}
              value={trainShare}
              disabled={!editable || train.isPending || dataset.evaluation?.state === "SEALED"}
              onChange={(event) => setTrainShare(Number(event.target.value))}
            />
            <small className="muted">
              Split kronologis (default 70/15/15): {pct(trainShare, 0)} data terlama untuk Training, {pct(rest, 0)} berikutnya untuk Validation (penyetelan threshold & seleksi model), dan {pct(rest, 0)} terbaru untuk Testing (cek stabilitas & overfitting).
            </small>
          </label>
        </div>
      </div>

      <div className="lab-prep-grid">
        <div className="lab-panel-box">
          <div className="lab-panel-head">
            <div>
              <h3>Preprocessing (Encoding &amp; Scaling)</h3>
              <p className="small muted">Di-fit hanya pada Training ({pct(trainShare, 0)}), lalu diterapkan identik ke Validation, Testing, dan Monitoring.</p>
            </div>
            <span className="badge badge-blue">Train-only fit</span>
          </div>
          <div className="lab-prep-fields">
            <label>
              Categorical Encoding
              <select
                value={categoricalEncoding}
                disabled={!editable || train.isPending}
                onChange={(event) => setCategoricalEncoding(event.target.value as LabCategoricalEncoding)}
              >
                {encodingOptions.map((opt) => (
                  <option key={opt.key} value={opt.key}>{opt.label}</option>
                ))}
              </select>
              {selectedEncoding && <small className="muted">{selectedEncoding.description}</small>}
            </label>
            <label>
              Numeric Scaler
              <select
                value={scaler}
                disabled={!editable || train.isPending}
                onChange={(event) => setScaler(event.target.value as LabScaler)}
              >
                {scalerOptions.map((opt) => (
                  <option key={opt.key} value={opt.key}>{opt.label}</option>
                ))}
              </select>
              {selectedScaler && <small className="muted">{selectedScaler.description}</small>}
            </label>
          </div>
          {imbalanceStrategy === "smote" && scaler === "none" && (
            <p className="notice lab-note">
              SMOTE menghitung jarak tetangga (k-NN); disarankan mengaktifkan <strong>StandardScaler</strong> atau <strong>RobustScaler</strong> agar fitur bernominal besar tidak mendominasi jarak.
            </p>
          )}
        </div>

        <div className="lab-panel-box">
          <div className="lab-panel-head">
            <div>
              <h3>Penanganan Imbalanced Data</h3>
              <p className="small muted">Resampling hanya diterapkan ke Training ({pct(trainShare, 0)}) untuk model supervised; Validation &amp; Testing tetap distribusi asli.</p>
            </div>
            {imbalance && (
              <span className={`badge ${imbalanceBadgeClass(imbalance.severity)}`}>
                {imbalance.severity_label}
              </span>
            )}
          </div>
          {imbalance && (
            <div className="lab-imbalance-banner" role="status">
              <div className="lab-imbalance-stats">
                <span>Rasio kelas: <strong className="mono">{imbalance.ratio_label}</strong></span>
                <span>Positif: <strong>{num(imbalance.positives)}</strong> ({pct(imbalance.positive_rate, 2)})</span>
                <span>Negatif: <strong>{num(imbalance.negatives)}</strong></span>
              </div>
              <p className="small muted">
                <strong>Rekomendasi ({IMBALANCE_LABELS[imbalance.recommended_strategy] ?? imbalance.recommended_strategy}):</strong>{" "}
                {imbalance.recommendation_reason}
              </p>
            </div>
          )}
          <fieldset className="lab-radio-list">
            <legend className="sr-only">Strategi imbalanced data</legend>
            {imbalanceOptions.map((opt) => {
              const checked = imbalanceStrategy === opt.key;
              const isRec = imbalance?.recommended_strategy === opt.key;
              return (
                <label key={opt.key} className={`lab-radio-item ${checked ? "is-on" : ""}`}>
                  <input
                    type="radio"
                    name={`imbalance-${dataset.id}`}
                    value={opt.key}
                    checked={checked}
                    disabled={!editable || train.isPending}
                    onChange={() => setImbalanceStrategy(opt.key as LabImbalanceStrategy)}
                  />
                  <span>
                    <strong>
                      {opt.label}
                      {isRec && <span className="badge badge-blue lab-rec-badge">Disarankan</span>}
                    </strong>
                    <small>{opt.description}</small>
                  </span>
                </label>
              );
            })}
          </fieldset>
        </div>
      </div>

      <div className="lab-train-actions">
        {editable ? (
          <button type="button" onClick={() => train.mutate()} disabled={train.isPending || !groups.length || !models.length}>
            <Icon name="activity" size={16} />
            {train.isPending ? "Mempelajari contoh..." : "Pelajari pola & bandingkan hasil"}
          </button>
        ) : (
          <p className="muted">Pelatihan dilakukan oleh petugas data atau analis. Hasil uji akhir pada file ini harus belum dibuka; hasil lama yang sudah terlihat tidak dapat dianggap sebagai uji baru.</p>
        )}
        {train.isPending && (
          <div className="processing-state" role="status">
            <span className="spinner" />
            Mempelajari {num(dataset.validation?.usable_rows)} contoh dengan {models.length} pendekatan ({ENCODING_LABELS[categoricalEncoding]} · {SCALER_LABELS[scaler]} · {IMBALANCE_LABELS[imbalanceStrategy]}). Tunggu hingga hasil tersedia.
          </div>
        )}
        {train.error && <p className="error" role="alert">{errorMessage(train.error)}</p>}
      </div>
    </section>
  );
}

// --- step 4: results & threshold -----------------------------------------------------------------

function CurveChart({ curve, index, defaultIndex }: { curve: LabCurvePoint[]; index: number; defaultIndex: number }) {
  const width = 560;
  const height = 170;
  const pad = { left: 34, right: 10, top: 10, bottom: 24 };
  const x = (i: number) => pad.left + (curve.length > 1 ? (i / (curve.length - 1)) * (width - pad.left - pad.right) : 0);
  const y = (v: number) => pad.top + (1 - v) * (height - pad.top - pad.bottom);
  function path(key: "precision" | "recall"): string {
    let d = "";
    let pen = false;
    curve.forEach((point, i) => {
      const value = point[key];
      if (value === null) {
        pen = false;
        return;
      }
      d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(value).toFixed(1)} `;
      pen = true;
    });
    return d;
  }
  return (
    <svg className="lab-chart" viewBox={`0 0 ${width} ${height}`} role="img"
      aria-label="Kurva Precision dan Recall pada Validation untuk setiap nilai threshold; angka rinci tersedia di samping grafik">
      {[0, 0.5, 1].map((v) => (
        <g key={v}>
          <line x1={pad.left} x2={width - pad.right} y1={y(v)} y2={y(v)} className="lab-chart-grid" />
          <text x={pad.left - 6} y={y(v) + 4} textAnchor="end" className="lab-chart-label">{v * 100}%</text>
        </g>
      ))}
      <line x1={x(defaultIndex)} x2={x(defaultIndex)} y1={pad.top} y2={height - pad.bottom} className="lab-chart-default" />
      <path d={path("precision")} className="lab-chart-precision" />
      <path d={path("recall")} className="lab-chart-recall" />
      <line x1={x(index)} x2={x(index)} y1={pad.top} y2={height - pad.bottom} className="lab-chart-cursor" />
      <text x={pad.left} y={height - 6} className="lab-chart-label">Batas rendah · lebih banyak ditandai</text>
      <text x={width - pad.right} y={height - 6} textAnchor="end" className="lab-chart-label">Batas tinggi · lebih sedikit ditandai</text>
    </svg>
  );
}

function ConfusionMatrixCard({
  title,
  tone,
  point,
  ranking,
}: {
  title: string;
  tone: "validation" | "test";
  point: LabCurvePoint | null | undefined;
  ranking?: LabRanking | null;
}) {
  if (!point) {
    return (
      <div className={`lab-cm-card lab-cm-${tone}`}>
        <div className="lab-cm-head">
          <strong>{title}</strong>
          <span className="badge">Belum tersedia</span>
        </div>
        <p className="small muted">Data Confusion Matrix belum tersedia pada hasil percobaan lama ini.</p>
      </div>
    );
  }
  const total = point.tp + point.fp + point.fn + point.tn;
  const share = (count: number) => (total > 0 ? pct(count / total, 1) : "–");
  const acc = pointAccuracy(point);

  return (
    <div className={`lab-cm-card lab-cm-${tone}`}>
      <div className="lab-cm-head">
        <div>
          <strong>{title}</strong>
          <small className="muted">{num(total)} transaksi · threshold {threshold(point.threshold)}</small>
        </div>
        <span className={`badge ${tone === "validation" ? "badge-blue" : ""}`}>
          PR-AUC {dec(ranking?.average_precision)}
        </span>
      </div>
      <div className="table-scroll">
        <table className="lab-cm-table" aria-label={`Confusion Matrix ${title}`}>
          <thead>
            <tr>
              <th aria-label="Aktual / Prediksi" />
              <th>Prediksi Positif</th>
              <th>Prediksi Negatif</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th>Aktual Positif</th>
              <td className="lab-cm-cell lab-cm-tp">
                <span className="lab-cm-tag">TP</span>
                <strong>{num(point.tp)}</strong>
                <small>{share(point.tp)}</small>
              </td>
              <td className="lab-cm-cell lab-cm-fn">
                <span className="lab-cm-tag">FN</span>
                <strong>{num(point.fn)}</strong>
                <small>{share(point.fn)}</small>
              </td>
            </tr>
            <tr>
              <th>Aktual Negatif</th>
              <td className="lab-cm-cell lab-cm-fp">
                <span className="lab-cm-tag">FP</span>
                <strong>{num(point.fp)}</strong>
                <small>{share(point.fp)}</small>
              </td>
              <td className="lab-cm-cell lab-cm-tn">
                <span className="lab-cm-tag">TN</span>
                <strong>{num(point.tn)}</strong>
                <small>{share(point.tn)}</small>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <dl className="lab-cm-summary">
        <div><dt>Precision</dt><dd>{pct(point.precision)}</dd></div>
        <div><dt>Recall</dt><dd>{pct(point.recall)}</dd></div>
        <div><dt>F1-Score</dt><dd>{pct(point.f1)}</dd></div>
        <div><dt>Accuracy</dt><dd>{pct(acc)}</dd></div>
      </dl>
    </div>
  );
}

function ResultsStep({ run, canWrite, onReview }: { run: LabRun; canWrite: boolean; onReview: () => void }) {
  const queryClient = useQueryClient();
  const results = run.results;
  const [modelKey, setModelKey] = useState(results.best_model);
  const model = results.models.find((m) => m.key === modelKey) ?? results.models[0];
  const [index, setIndex] = useState(model.default_index);
  const [saved, setSaved] = useState<LabSavedModel | null>(null);
  useEffect(() => {
    setModelKey(run.evaluation?.model_key ?? results.best_model);
    setSaved(null);
  }, [run.id, results.best_model, run.evaluation?.model_key]);
  useEffect(() => {
    setIndex(run.evaluation?.model_key === model.key && run.evaluation.threshold_index != null
      ? run.evaluation.threshold_index : model.default_index);
    setSaved(null);
  }, [model.key, model.default_index, run.evaluation?.model_key, run.evaluation?.threshold_index]);
  const save = useMutation({
    mutationFn: () => saveLabModel(run.id, model.key, index),
    onSuccess: (result) => {
      setSaved(result);
      void queryClient.invalidateQueries({ queryKey: ["lab-run", run.id] });
      void queryClient.invalidateQueries({ queryKey: ["models"] });
      void queryClient.invalidateQueries({ queryKey: ["lab-models"] });
      void queryClient.invalidateQueries({ queryKey: ["lab-dataset", run.dataset_id] });
      void queryClient.invalidateQueries({ queryKey: ["lab-datasets"] });
    },
  });
  const safeIndex = Math.min(index, model.validation_curve.length - 1);
  const point = model.validation_curve[safeIndex];
  const testPoint = model.test_curve?.[safeIndex] ?? model.test_at_threshold ?? model.test_at_default ?? null;
  const trainShare = results.protocol?.train_share ?? run.config?.train_share ?? 0.7;
  const valShare = results.protocol?.validation_share ?? (1 - trainShare) / 2;
  const testShare = results.protocol?.test_share ?? (1 - trainShare) / 2;
  const trainPctLabel = pct(trainShare, 0);
  const valPctLabel = pct(valShare, 0);
  const testPctLabel = pct(testShare, 0);
  const categories = useMemo(() => {
    const names = new Set<string>();
    results.models.forEach((m) => m.validation_by_category?.forEach((c) => names.add(c.category)));
    return [...names];
  }, [results.models]);
  const savedHere = run.saved_versions.filter((v) => v.model_key === model.key);
  const evaluation = run.evaluation;
  const final = evaluation?.selected_final;
  const locked = !!saved || ["REVEALED", "LEGACY_EXPOSED"].includes(evaluation?.state ?? "");

  return (
    <>
      <section className="card lab-section" aria-labelledby="lab-step-4">
        <div className="section-head">
          <div>
            <span className="section-kicker">LANGKAH 4</span>
            <h2 id="lab-step-4">Perbandingan Evaluasi: Validation ({valPctLabel}) vs. Testing ({testPctLabel})</h2>
            <p>
              Model dilatih pada <strong>Training ({trainPctLabel})</strong> dan threshold dipilih pada <strong>Validation ({valPctLabel})</strong>.
              Bandingkan metrik <strong>Validation ({valPctLabel})</strong> dan <strong>Testing ({testPctLabel})</strong> secara langsung untuk mengecek stabilitas dan indikasi overfitting.
            </p>
          </div>
        </div>
        {evaluation?.state === "LEGACY_EXPOSED" && <p className="notice lab-note">Percobaan lama ini sudah menampilkan hasil uji. Hasilnya tetap dapat dibaca sebagai riwayat.</p>}
        {evaluation?.state === "REVEALED" && <p className="notice lab-note">Pilihan akhir untuk file ini sudah dikunci sebagai rancangan model. Hasil perbandingan tetap dapat dibaca.</p>}
        <EvaluationGuide />
        <div className="lab-run-pills" aria-label="Konfigurasi konteks, preprocessing, dan imbalanced data">
          <span className="badge badge-blue">
            Konteks: {CONTEXT_LABELS[results.context_type ?? results.protocol?.context_type ?? "FRAUD"]}
          </span>
          {results.preprocessing && (
            <>
              <span className="badge badge-blue">
                Encoding: {ENCODING_LABELS[results.preprocessing.categorical_encoding] ?? results.preprocessing.categorical_encoding}
              </span>
              <span className="badge badge-blue">
                Scaler: {SCALER_LABELS[results.preprocessing.scaler] ?? results.preprocessing.scaler}
              </span>
            </>
          )}
          {results.imbalance && (
            <span className={`badge ${imbalanceBadgeClass(results.imbalance.severity)}`}>
              Imbalance: {IMBALANCE_LABELS[results.imbalance.strategy] ?? results.imbalance.strategy}
              {results.imbalance.train_after.rows !== results.imbalance.train_before.rows && (
                <> ({num(results.imbalance.train_before.rows)} → {num(results.imbalance.train_after.rows)} baris Training)</>
              )}
            </span>
          )}
        </div>
        <div className="lab-split">
          {(["train", "validation", "test"] as const).map((part) => (
            <div key={part} className="lab-split-part">
              <span>
                {part === "train"
                  ? `1. Training (${trainPctLabel})`
                  : part === "validation"
                    ? `2. Validation (${valPctLabel})`
                    : `3. Testing (${testPctLabel})`}
              </span>
              <strong>{num(results.split[part].rows)} baris</strong>
              <small>
                {results.split[part].positives != null
                  ? `${num(results.split[part].positives)} positif · `
                  : "jumlah positif tidak tercatat · "}
                {dateOnly(results.split[part].date_from)} – {dateOnly(results.split[part].date_to)}
              </small>
            </div>
          ))}
        </div>
        <div className="table-scroll">
          <table className="table lab-compare">
            <thead>
              <tr>
                <th>Algoritma</th>
                <th>Partisi</th>
                <th className="num">PR-AUC</th>
                <th className="num">Precision</th>
                <th className="num">Recall</th>
                <th className="num">F1-Score</th>
                <th className="num">Accuracy</th>
                <th>Stabilitas (Val − Test)</th>
              </tr>
            </thead>
            {results.models.map((m: LabModelResult) => {
              const valDef = m.validation_at_default ?? m.validation_curve[m.default_index];
              const testDef = m.test_at_default ?? m.test_at_threshold ?? m.test_curve?.[m.default_index] ?? null;
              const valAcc = pointAccuracy(valDef);
              const testAcc = pointAccuracy(testDef);
              const stab = m.stability;
              const isBest = m.key === results.best_model;
              return (
                <tbody key={m.key} className={`lab-compare-group ${isBest ? "is-best" : ""}`}>
                  <tr className="lab-compare-val">
                    <td rowSpan={2} className="lab-compare-model">
                      <div>
                        <strong>{m.name}</strong>
                        {isBest && <span className="badge badge-blue lab-best">PR-AUC Validation tertinggi</span>}
                      </div>
                      <div className="lab-compare-meta">
                        <span className={`lab-kind lab-kind-${m.kind}`}>{kindLabel(m.kind)}</span>
                        <span className="small muted">{num(m.seconds, 1)} s · {num(valDef.flagged_per_10k, 0)} / 10.000 ditandai</span>
                      </div>
                    </td>
                    <td><span className="lab-part-pill lab-part-val">Validation ({valPctLabel})</span></td>
                    <td className="num mono">{dec(m.validation_ranking.average_precision)}</td>
                    <td className="num mono">{pct(valDef.precision)}</td>
                    <td className="num mono">{pct(valDef.recall)}</td>
                    <td className="num mono">{pct(valDef.f1)}</td>
                    <td className="num mono">{pct(valAcc)}</td>
                    <td rowSpan={2} className="lab-stability-cell">
                      {stab ? (
                        <div className="lab-stability">
                          <span className={`badge ${stabilityBadgeClass(stab.status)}`}>{stab.label}</span>
                          <span className="lab-delta mono">Δ F1: {signedPp(stab.delta_f1)}</span>
                          <span className="lab-delta mono">Δ PR-AUC: {signedDec(stab.delta_pr_auc)}</span>
                        </div>
                      ) : (
                        <span className="small muted">–</span>
                      )}
                    </td>
                  </tr>
                  <tr className="lab-compare-test">
                    <td><span className="lab-part-pill lab-part-test">Testing ({testPctLabel})</span></td>
                    <td className="num mono">{dec(m.test_ranking?.average_precision)}</td>
                    <td className="num mono">{pct(testDef?.precision)}</td>
                    <td className="num mono">{pct(testDef?.recall)}</td>
                    <td className="num mono">{pct(testDef?.f1)}</td>
                    <td className="num mono">{pct(testAcc)}</td>
                  </tr>
                </tbody>
              );
            })}
          </table>
        </div>
        <p className="small muted lab-footnote">
          Threshold default dipilih berdasarkan <strong>F1-Score</strong> tertinggi pada <strong>Validation ({valPctLabel})</strong> lalu diterapkan identik ke <strong>Testing ({testPctLabel})</strong>.
          Delta positif (<code>Val − Test &gt; 0</code>) menunjukkan penurunan skor pada Testing; penurunan ≥ 10 pp ditandai sebagai indikasi overfitting.
          Percobaan {formatDateTime(run.created_at)} · {num(run.seconds, 1)} detik.
        </p>
        {results.positive_category_coverage?.train && (
          <p className="notice lab-note">
            Sebaran positif per jenis kasus — Training ({trainPctLabel}): {Object.entries(results.positive_category_coverage.train).map(([name, count]) => `${categoryName(name)} ${num(count)}`).join(" · ") || "tidak ada"}.
            {" "}Validation ({valPctLabel}): {Object.entries(results.positive_category_coverage.validation ?? {}).map(([name, count]) => `${categoryName(name)} ${num(count)}`).join(" · ") || "tidak ada"}.
            {results.positive_category_coverage.test && (
              <>{" "}Testing ({testPctLabel}): {Object.entries(results.positive_category_coverage.test).map(([name, count]) => `${categoryName(name)} ${num(count)}`).join(" · ") || "tidak ada"}.</>
            )}
          </p>
        )}
        {categories.length > 0 && (
          <div className="table-scroll">
            <table className="table lab-categories">
              <thead>
                <tr>
                  <th>Jenis kasus (Validation {valPctLabel} · threshold default)</th>
                  {results.models.map((m) => <th key={m.key} className="num">{m.name}</th>)}
                </tr>
              </thead>
              <tbody>
                {categories.map((category) => (
                  <tr key={category}>
                    <td>{categoryName(category)}<small className="lab-category-code mono">{category}</small></td>
                    {results.models.map((m) => {
                      const c = m.validation_by_category?.find((x) => x.category === category);
                      const tc = m.test_by_category?.find((x) => x.category === category);
                      return (
                        <td key={m.key} className="num">
                          {c ? `${num(c.caught)} / ${num(c.positives)}` : "–"}
                          {tc && <small className="lab-category-code">Test: {num(tc.caught)} / {num(tc.positives)}</small>}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <details className="lab-features-used">
          <summary>
            Lihat {results.features.used.length} fitur yang dipakai
            {results.features.unusable.length > 0 && ` · ${results.features.unusable.length} tidak tersedia pada contoh ini`}
          </summary>
          <p className="small">
            <strong>Dipakai:</strong> {results.features.used.map(featureDisplayName).join(", ")}
          </p>
          {results.features.unusable.length > 0 && (
            <p className="small muted">
              <strong>Tidak memiliki variasi atau tidak tersedia:</strong> {results.features.unusable.map(featureDisplayName).join(", ")}
            </p>
          )}
        </details>
      </section>

      <section className="card lab-section" aria-labelledby="lab-threshold">
        <div className="section-head">
          <div>
            <span className="section-kicker">LANGKAH 4 · THRESHOLD &amp; CONFUSION MATRIX</span>
            <h2 id="lab-threshold">Atur threshold &amp; inspeksi Confusion Matrix</h2>
            <p>
              Threshold adalah skor minimum untuk menandai transaksi. Menurunkannya menaikkan Recall namun dapat menambah False Positive (FP);
              menaikkannya menaikkan Precision namun dapat menambah False Negative (FN).
            </p>
          </div>
          <div className="lab-model-tabs" role="group" aria-label="Pilih algoritma untuk diinspeksi">
            {results.models.map((m) => (
              <button
                key={m.key}
                type="button"
                disabled={save.isPending || locked}
                aria-pressed={m.key === model.key}
                className={m.key === model.key ? "is-active" : "button-secondary"}
                onClick={() => setModelKey(m.key)}
              >
                {m.name}
              </button>
            ))}
          </div>
        </div>
        <div className="lab-threshold-layout">
          <div>
            <CurveChart curve={model.validation_curve} index={safeIndex} defaultIndex={model.default_index} />
            <div className="lab-legend small">
              <span className="lab-legend-precision">Precision</span>
              <span className="lab-legend-recall">Recall</span>
              <span className="lab-legend-default">Threshold default (F1-Score tertinggi · Validation)</span>
            </div>
            <label className="lab-slider">
              Threshold: {threshold(point.threshold)} · titik {safeIndex + 1} dari {model.validation_curve.length}
              <input
                type="range"
                min={0}
                max={model.validation_curve.length - 1}
                step={1}
                value={safeIndex}
                disabled={locked || save.isPending}
                onChange={(event) => {
                  setIndex(Number(event.target.value));
                  setSaved(null);
                }}
              />
            </label>
            <div className="lab-slider-actions">
              <button type="button" className="button-secondary" disabled={locked || save.isPending} onClick={() => setIndex(model.default_index)}>
                Gunakan threshold default
              </button>
            </div>
          </div>
          <div className="lab-metrics">
            <div className="lab-metric">
              <span>Precision · Validation ({valPctLabel})</span>
              <strong>{pct(point.precision)}</strong>
              <small>Testing ({testPctLabel}): {pct(testPoint?.precision)}</small>
            </div>
            <div className="lab-metric">
              <span>Recall · Validation ({valPctLabel})</span>
              <strong>{pct(point.recall)}</strong>
              <small>Testing ({testPctLabel}): {pct(testPoint?.recall)}</small>
            </div>
            <div className="lab-metric">
              <span>F1-Score · Validation ({valPctLabel})</span>
              <strong>{pct(point.f1)}</strong>
              <small>Testing ({testPctLabel}): {pct(testPoint?.f1)}</small>
            </div>
            <div className="lab-metric">
              <span>Accuracy · Validation ({valPctLabel})</span>
              <strong>{pct(pointAccuracy(point))}</strong>
              <small>Testing ({testPctLabel}): {pct(pointAccuracy(testPoint))}</small>
            </div>
            <div className="lab-metric">
              <span>PR-AUC · Validation ({valPctLabel})</span>
              <strong>{dec(model.validation_ranking.average_precision)}</strong>
              <small>Testing ({testPctLabel}): {dec(model.test_ranking?.average_precision)}</small>
            </div>
            <div className="lab-metric">
              <span>Ditandai / 10.000 transaksi</span>
              <strong>{num(point.flagged_per_10k, 0)}</strong>
              <small>Testing ({testPctLabel}): {num(testPoint?.flagged_per_10k, 0)}</small>
            </div>
            {!!model.validation_category_curve?.[safeIndex]?.length && (
              <div className="small lab-plain">
                <strong>Kasus tertangkap pada threshold ini (Validation {valPctLabel})</strong>
                {model.validation_category_curve[safeIndex].map((c) => (
                  <p key={c.category}>{categoryName(c.category)}: {num(c.caught)} / {num(c.positives)} positif tertangkap.</p>
                ))}
              </div>
            )}
            {model.top_features.length > 0 && (
              <div className="lab-top-features">
                <h3>Fitur paling berpengaruh ({model.name})</h3>
                <ol>
                  {model.top_features.slice(0, 5).map((f) => (
                    <li key={f.feature} title={featureExplanation(f.feature)}>
                      <span>{featureDisplayName(f.feature)}</span>
                      <span className="lab-bar"><span style={{ width: `${Math.max(4, 100 * f.share)}%` }} /></span>
                      <small>{pct(f.share, 0)}</small>
                    </li>
                  ))}
                </ol>
              </div>
            )}
            {model.kind === "unsupervised" && (
              <p className="notice lab-note">
                Isolation Forest mempelajari pola tanpa label saat training. Label hanya dipakai untuk mengevaluasi dan memilih threshold default pada Validation.
              </p>
            )}
          </div>
        </div>

        <div className="lab-cm-section">
          <div className="lab-cm-section-head">
            <h3>Confusion Matrix 2×2 — {model.name}</h3>
            <span className="small muted">Perbandingan langsung pada threshold {threshold(point.threshold)}</span>
          </div>
          <div className="lab-cm-grid">
            <ConfusionMatrixCard
              title={`Validation (${valPctLabel})`}
              tone="validation"
              point={point}
              ranking={model.validation_ranking}
            />
            <ConfusionMatrixCard
              title={`Testing (${testPctLabel})`}
              tone="test"
              point={testPoint}
              ranking={model.test_ranking}
            />
          </div>
        </div>
      </section>

      <section className="card lab-section" aria-labelledby="lab-step-5">
        <div className="section-head">
          <div>
            <span className="section-kicker">LANGKAH 5</span>
            <h2 id="lab-step-5">Simpan satu pilihan untuk ditinjau</h2>
            <p>Model dan threshold pilihan Anda disimpan sebagai rancangan (DRAFT). Penanggung jawab kepatuhan (MLRO) perlu menyetujuinya sebelum dipakai pada transaksi baru.</p>
          </div>
        </div>
        <div className="lab-save">
          <dl className="facts">
            <dt>Algoritma</dt>
            <dd>{model.name} · {kindLabel(model.kind)}</dd>
            <dt>Threshold</dt>
            <dd className="mono">{threshold(point.threshold)}{safeIndex === model.default_index ? " (threshold default)" : ""}</dd>
            <dt>Validation ({valPctLabel})</dt>
            <dd>
              PR-AUC {dec(model.validation_ranking.average_precision)} · Precision {pct(point.precision)} · Recall {pct(point.recall)} · F1-Score {pct(point.f1)} · Accuracy {pct(pointAccuracy(point))}
            </dd>
            <dt>Testing ({testPctLabel})</dt>
            <dd>
              PR-AUC {dec(model.test_ranking?.average_precision)} · Precision {pct(testPoint?.precision)} · Recall {pct(testPoint?.recall)} · F1-Score {pct(testPoint?.f1)} · Accuracy {pct(pointAccuracy(testPoint))}
            </dd>
            <dt>Contoh sumber</dt>
            <dd>{run.dataset_name}</dd>
          </dl>
          <p className="notice lab-note">Menyimpan akan mengunci pilihan model dan threshold ini sebagai versi DRAFT untuk persetujuan MLRO. Skor model bukan persentase kemungkinan fraud.</p>
          {canWrite && (
            <button type="button" onClick={() => save.mutate()} disabled={save.isPending || locked}>
              <Icon name="check" size={16} />
              {save.isPending ? "Mengunci pilihan & menyimpan..." : locked ? "Pilihan akhir sudah dikunci" : "Kunci pilihan & simpan rancangan"}
            </button>
          )}
          {save.error && <p className="error" role="alert">{errorMessage(save.error)}</p>}
          {saved && !final && (
            <div className="lab-saved" role="status">
              <p>
                <strong>{saved.already_saved ? "Sudah tersimpan sebelumnya" : "Tersimpan"}</strong> sebagai{" "}
                <span className="mono">{saved.version}</span> <span className="badge badge-amber">{saved.state}</span>
              </p>
              <p>
                <strong>Testing ({testPctLabel}):</strong> PR-AUC {dec(saved.test_ranking?.average_precision)} · Precision {pct(saved.test.precision)} · Recall{" "}
                {pct(saved.test.recall)} · F1-Score {pct(saved.test.f1)} · Accuracy {pct(pointAccuracy(saved.test))} · {num(saved.test.flagged_per_10k, 0)} ditandai / 10.000 transaksi.
              </p>
              <p className="small muted">
                Rancangan belum dipakai memeriksa transaksi baru. Selanjutnya analis mengajukannya, MLRO menyetujui
                (langkah 6), lalu petugas data mengunggah transaksi baru (langkah 7).
              </p>
              <div className="lab-saved-links">
                <a href="#lab-step-6" className="btn-link" onClick={onReview}>
                  Ke persetujuan model <Icon name="arrow-right" size={14} />
                </a>
                <Link to="/model-flags" className="btn-link button-secondary">
                  Lihat hasil otomatis
                </Link>
              </div>
            </div>
          )}
          {final && (
            <div className="lab-saved" role="status">
              <strong>Pilihan akhir tersimpan · {final.version}</strong>
              <p>
                Testing ({testPctLabel}): PR-AUC {dec(final.at_threshold.average_precision)} · Precision {pct(final.at_threshold.precision)} · Recall {pct(final.at_threshold.recall)} · F1-Score {pct(final.at_threshold.f1)} · Accuracy {pct(pointAccuracy(final.at_threshold))} · {num(final.at_threshold.flagged_per_10k)} ditandai / 10.000 transaksi.
              </p>
              {final.by_category?.map((c) => <p key={c.category} className="small">{categoryName(c.category)}: {num(c.caught)} / {num(c.positives)} positif tertangkap.</p>)}
            </div>
          )}
          {!saved && savedHere.length > 0 && (
            <p className="small muted">
              Versi tersimpan dari percobaan ini: {savedHere.map((v) => v.version).join(", ")}
            </p>
          )}
        </div>
      </section>
    </>
  );
}

// --- page ----------------------------------------------------------------------------------------

/** How far the selected dataset has come through the seven steps (0-based index of the current one). */
function stepReached(
  ready: boolean,
  hasDataset: boolean,
  run: LabRun | null,
  models: LabModelsResponse | undefined,
  datasetId: string | null,
  monitored: string | null,
): number {
  if (!hasDataset) return 0;
  if (!ready) return 1;
  const own = (models?.items ?? []).filter((v) => v.dataset_id === datasetId);
  if (own.some((v) => v.state === "ACTIVE")) return monitored === datasetId ? 7 : 6;
  if (own.some((v) => v.state === "PENDING_APPROVAL")) return 5;
  if (own.some((v) => v.state === "DRAFT") || run?.saved_versions.length) return 4;
  return run ? 3 : 2;
}

export function LabPage() {
  const { user } = useAuth();
  const [workspace, setWorkspace] = useState<"prepare" | "use">(() => user?.role === "ROLE_MLRO" ? "use" : "prepare");
  const canWrite = !!user && WRITER_ROLES.includes(user.role);
  const options = useQuery({ queryKey: ["lab-options"], queryFn: fetchLabOptions, staleTime: Infinity });
  const datasets = useQuery({ queryKey: ["lab-datasets"], queryFn: fetchLabDatasets });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  useEffect(() => {
    if (!selectedId && datasets.data?.length) setSelectedId(datasets.data[0].id);
  }, [datasets.data, selectedId]);
  const dataset = useQuery({
    queryKey: ["lab-dataset", selectedId],
    queryFn: () => fetchLabDataset(selectedId as string),
    enabled: !!selectedId,
  });
  useEffect(() => {
    setRunId(dataset.data?.runs[0]?.id ?? null);
    // Only when another dataset is opened; a new run sets runId itself.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dataset.data?.id]);
  const run = useQuery({
    queryKey: ["lab-run", runId],
    queryFn: () => fetchLabRun(runId as string),
    enabled: !!runId,
  });
  const labModels = useQuery({ queryKey: ["lab-models"], queryFn: fetchLabModels });
  const [monitored, setMonitored] = useState<string | null>(null);
  const [llmSuggestion, setLlmSuggestion] = useState<LabLlmSuggestOut | null>(null);
  const ready = dataset.data?.status === "MAPPED" && !!dataset.data.validation?.ready;
  const reached = stepReached(ready, !!dataset.data, run.data ?? null, labModels.data, selectedId, monitored);
  const selectedModels = (labModels.data?.items ?? []).filter((version) => version.dataset_id === selectedId);
  const activeModel = selectedModels.find((version) => version.state === "ACTIVE");
  const pendingModel = selectedModels.find((version) => version.state === "PENDING_APPROVAL");
  const draftModel = selectedModels.find((version) => version.state === "DRAFT");

  function goToStep(index: number) {
    setWorkspace(index < 5 ? "prepare" : "use");
    window.requestAnimationFrame(() => document.getElementById(`lab-step-${index + 1}`)?.scrollIntoView({ block: "start" }));
  }

  return (
    <div className="lab-page">
      <div className="page-header">
        <div>
          <span className="page-kicker">ATUR DETEKSI</span>
          <h1>Pemeriksaan otomatis, langkah demi langkah</h1>
          <p>Siapkan contoh, bandingkan hasil, lalu minta persetujuan sebelum pemeriksaan digunakan pada transaksi baru.</p>
        </div>
        <Link to="/guide#istilah" className="btn-link button-secondary"><Icon name="info" size={17} /> Panduan istilah</Link>
      </div>
      <div className="lab-welcome">
        <span className="lab-welcome-icon"><Icon name="layers" size={28} /></span>
        <div><h2>Model adalah cara sistem membaca pola.</h2><p>Model memberi skor berdasarkan contoh. Hasil yang ditandai perlu ditinjau manusia; status aktif belum menjamin ketepatan.</p></div>
        <span className="badge badge-blue">Lingkungan simulasi</span>
      </div>
      <div className="lab-workspace-tabs" role="group" aria-label="Bagian pengaturan deteksi">
        <button type="button" className={workspace === "prepare" ? "is-active" : "button-secondary"} aria-pressed={workspace === "prepare"} onClick={() => setWorkspace("prepare")}>
          <span className="lab-workspace-number">01</span><span><strong>Siapkan & uji</strong><small>Contoh, kolom, dan perbandingan hasil</small></span>
        </button>
        <button type="button" className={workspace === "use" ? "is-active" : "button-secondary"} aria-pressed={workspace === "use"} onClick={() => setWorkspace("use")}>
          <span className="lab-workspace-number">02</span><span><strong>Setujui & gunakan</strong><small>Persetujuan dan pemeriksaan data baru</small></span>
        </button>
      </div>
      {(activeModel || pendingModel || draftModel) && <div className="lab-current-status">
        <Icon name={activeModel ? "check" : pendingModel ? "clock" : "file"} size={21} />
        <div><strong>Status contoh ini: {activeModel ? "model sudah aktif" : pendingModel ? "menunggu persetujuan" : "rancangan tersimpan"}</strong><p>{activeModel ? "Versi yang disetujui dapat memeriksa unggahan baru. Status aktif tidak menjamin ketepatan deteksi." : pendingModel ? "Pengajuan perlu ditinjau penanggung jawab kepatuhan yang berbeda dari pengaju." : "Rancangan perlu diajukan analis sebelum ditinjau penanggung jawab kepatuhan."}</p></div>
        <button type="button" className="button-secondary" onClick={() => goToStep(activeModel && ready ? 6 : 5)}>{activeModel && ready ? "Periksa data baru" : pendingModel && user?.role === "ROLE_MLRO" ? "Tinjau pengajuan" : draftModel && !pendingModel && user?.role === "ROLE_ANALYST" ? "Ajukan rancangan" : "Lihat persetujuan"}<Icon name="arrow-right" size={16} /></button>
      </div>}
      <ProgressNavigation reached={reached} onStep={goToStep} />
      {(options.isPending || datasets.isPending) && <p className="loading-text" role="status">Memuat pengaturan pemeriksaan...</p>}
      {(options.error || datasets.error) && (
        <p className="error" role="alert">{errorMessage(options.error ?? datasets.error)}</p>
      )}
      {options.data && datasets.data && (
        <>
          <div hidden={workspace !== "prepare"} className="lab-workspace-panel">
          <DatasetStep
            options={options.data}
            datasets={datasets.data}
            selectedId={selectedId}
            canWrite={canWrite}
            onSelect={(id) => setSelectedId(id)}
          />
          {dataset.error && <p className="error" role="alert">{errorMessage(dataset.error)}</p>}
          {dataset.data && dataset.data.source_files_meta && dataset.data.source_files_meta.length > 1 && (
            <MultiTableJoinPanel
              dataset={dataset.data}
              canWrite={canWrite}
              onLlmSuggestion={(s) => setLlmSuggestion(s)}
            />
          )}
          {dataset.data && (
            <MappingStep
              options={options.data}
              dataset={dataset.data}
              canWrite={canWrite}
              externalLlmSuggestion={llmSuggestion}
            />
          )}
          {dataset.data && <EdaCleansingPanel dataset={dataset.data} canWrite={canWrite} />}
          {dataset.data && ready && (
            <TrainingStep
              options={options.data}
              dataset={dataset.data}
              canWrite={canWrite}
              onTrained={(trained) => setRunId(trained.id)}
            />
          )}
          {dataset.data && ready && dataset.data.runs.length > 1 && (
            <label className="lab-run-picker">
              Percobaan yang ditampilkan
              <select value={runId ?? ""} onChange={(event) => setRunId(event.target.value)}>
                {dataset.data.runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {formatDateTime(r.created_at)} · {r.models.length} model · PR-AUC Validation tertinggi: {r.best_model}
                  </option>
                ))}
              </select>
            </label>
          )}
          {run.isFetching && !run.data && <p className="loading-text" role="status">Memuat hasil percobaan...</p>}
          {run.error && <div className="card error" role="alert">
            <h2>Hasil percobaan belum dapat dibuka</h2>
            <p>{errorMessage(run.error)}</p>
            <p>Contoh yang dipilih tetap tersimpan. Coba muat hasil lagi sebelum membandingkan atau menyimpan pilihan.</p>
            <button type="button" className="button-secondary" onClick={() => void run.refetch()}>Coba muat hasil lagi</button>
          </div>}
          {run.data && ready && <ResultsStep run={run.data} canWrite={canWrite} onReview={() => goToStep(5)} />}
          </div>
          <div hidden={workspace !== "use"} className="lab-workspace-panel">
          {labModels.error && <p className="error" role="alert">{errorMessage(labModels.error)}</p>}
          {labModels.data && <ModelApprovalPanel data={labModels.data} role={user?.role} datasetId={selectedId} />}
          {labModels.data && dataset.data && ready && (
            <MonitorPanel
              dataset={dataset.data}
              models={labModels.data}
              canMonitor={user?.role === "ROLE_DATA_OPS"}
              maxBytes={options.data.max_upload_bytes}
              onResult={() => setMonitored(dataset.data?.id ?? null)}
            />
          )}
          {(!dataset.data || !ready) && <div className="card lab-next-help"><Icon name="info" size={23} /><div><h2>Pilih contoh yang kolomnya sudah cocok</h2><p>Untuk memeriksa data baru, petugas data perlu membuka kumpulan contoh yang sudah disiapkan. Persetujuan rancangan yang tersedia tetap dapat ditinjau di atas.</p><button type="button" className="button-secondary" onClick={() => setWorkspace("prepare")}>Ke penyiapan contoh <Icon name="arrow-right" size={16} /></button></div></div>}
          </div>
        </>
      )}
    </div>
  );
}
