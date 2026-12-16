# FCIP — Progress Status

**As of 4 December 2026 · roughly 20% of MVP scope (3 November estimate; not recounted by the appearance or UI/ML exercises)**

Supersedes any earlier progress figure. Scope definitions and architecture are
unchanged; see `PROJECT_CONTEXT.md` for current responses and open questions.

## 16 December — ML Lab Phase 5 (SQL Engine UNION ALL + JOIN, SQL Query Builder, LLM Auto-Suggest & 4-Table Monitoring)

Extends the Model Lab data pipeline to accept raw multi-table uploads alongside
100% backward-compatible single-file CSV/Parquet uploads, chaining seamlessly into
Phases 1–4 (`Raw Multi-File Upload -> In-Memory SQL Engine (UNION ALL + JOIN) ->
Column Mapping (Auto/LLM + manual override) -> Standardize -> EDA & Cleansing ->
Training -> Monitoring`).

- **Database & Storage (`0019_lab_multitable_join` + `0020_lab_join_sql`):** Adds
  `source_files_meta` (JSONB), `join_plan` (JSONB), `join_sql` (Text), and
  `inference_sql` (Text) to `lab_dataset`, persists multi-table raw files under
  `backend/storage/lab_datasets/<dataset_id>/` (ignored by Git), and refines
  `guard_lab_dataset_contract()` so multi-table datasets may regenerate their joined
  CSV only while editing `join_plan`/`join_sql`/`inference_sql` before training
  starts (single-file datasets and all post-training contracts remain strictly
  database-immutable).
- **In-Memory SQL Multi-Table Engine (`backend/app/ml/lab/multitable.py`):** Pins
  `duckdb==1.1.3` in `backend/requirements.txt` (with automatic built-in Python
  `sqlite3` read-only fallback). Automatically detects compatible sibling event
  tables to stack via `UNION ALL` (e.g. `mutasi_transaksi` + `mutasi_transfer` with
  heterogeneous column alignment), then `LEFT JOIN`s reference/dimension tables
  (`master_rekening`) and label tables (`kasus_fraud`). Enforces strict read-only
  SQL (`SELECT`/`WITH` only; blocks DDL/DML, multi-statements, external file reads,
  plus DuckDB `enable_external_access = false` / SQLite `set_authorizer`). Guards
  against many-to-many row explosions via `ROW_NUMBER()` CTE deduplication and
  generates/adapts `inference_sql` automatically without label table joins.
- **Privacy-Safe LLM Assist (`backend/app/ml/lab/llm_assist.py`):** Reuses the
  OpenAI-compatible client pattern (`LAB_LLM_*`, falling back to `NARRATIVE_LLM_*`),
  sends strictly metadata + at most 5 truncated sample rows (never full CSV),
  generates and dry-run validates `join_sql` / `inference_sql` + column mapping,
  and falls back deterministically to Indonesian/English banking heuristics. Both
  new modules are registered in `_code_hashes()`.
- **API, Frontend SQL Query Builder & 4-Table Demo Samples:** Extends
  `POST /lab/datasets` and `POST /lab/datasets/{id}/monitor` for `file` or `files`;
  adds `POST /lab/datasets/{id}/join-plan` (supporting both visual steps and edited
  `custom_sql`/`inference_sql`) and `POST /lab/datasets/{id}/suggest-llm`; adds the
  interactive **SQL Query Builder / Preview** (`Jalankan Query`, Training vs.
  Inference SQL tabs, inline 8-row preview, visual UNION ALL/JOIN builder) in
  `LabPage.tsx` and `inference_sql` preview in `MonitorPanel` (`LabDeploy.tsx`).
  Ships realistic 4-table demo CSVs (`master_rekening.csv`, `mutasi_transaksi.csv`,
  `mutasi_transfer.csv`, `kasus_fraud.csv` + 3 label-free inference files) in
  `scripts/sample_raw_multitable/`.

**Decisions I took myself** — AS-40/AS-41 (heuristic thresholds flagged explicitly
as non-FRD/TRD): `UNION ALL` sibling detection requires date+amount columns, schema
Jaccard `>= 0.45`, and transaction-ID overlap `< 0.20`; row-explosion guard threshold
`1.5×` rows (`+50` floor) deduplicating right keys via `ROW_NUMBER()`; key-inference
overlap `>= 5%` & score `>= 0.30`; monitoring table matching Jaccard `>= 0.45`;
LLM payload capped at `5` rows × `80` chars/cell; DuckDB primary with automatic
built-in `sqlite3` read-only fallback.
**Ringkasan capstone** — Fase 5 kini menggunakan mesin SQL in-memory (`DuckDB`
dengan fallback `SQLite`) yang mendukung `UNION ALL` + `LEFT JOIN` secara transparan
dan baca-saja (`SELECT` only), dilengkapi SQL Query Builder + preview langsung di
Langkah 1, adaptasi otomatis `inference_sql` tanpa tabel label untuk Monitoring,
bantuan AI/LLM aman privasi, serta sampel realistis 4 tabel perbankan.

## 16 December — ML Lab revision (Phases 1–4: 70/15/15 comparison, preprocessing/SMOTE, Fraud vs. AML context, interactive EDA & cleansing)

Revises the Model Lab module end-to-end across the four reviewer-requested areas
while preserving the single-file CSV/Parquet upload workflow (no multi-file upload,
auto-join, or LLM mapping) and keeping the existing V-TEKI theme and layout.

- **Phase 1 — 70/15/15 split, full metrics & Validation vs. Testing comparison:**
  Changes default `train_share` to `0.7` (70/15/15 chronological split), adds
  `accuracy = (tp + tn) / total`, opens `sealed_final_v2` to `open_comparison_v1`
  so every candidate algorithm is evaluated on both Validation (15%) and Testing
  (15%) without leaking test labels into training/threshold selection, reports
  stability/overfitting deltas (`STABLE` / `MODERATE_DRIFT` / `OVERFIT_RISK`),
  renders 2×2 Confusion Matrices for Validation and Testing, standardizes UI metric
  labels (`PR-AUC`, `Precision`, `Recall`, `F1-Score`, `Accuracy`, `Confusion
  Matrix`), and adds summary metrics to `VersionCard`.
- **Phase 2 — Train-only Preprocessing (Encoding & Scaling) + Imbalanced Data:**
  Adds `backend/app/ml/lab/preprocessing.py` and pins `imbalanced-learn==0.12.4`
  in `backend/requirements.txt` (with a deterministic `NearestNeighbors`/NumPy
  runtime fallback if a running container has not yet been rebuilt). Fits
  categorical encoding (`frequency` / `one_hot`) and numeric scaling (`standard` /
  `robust` / `minmax` / `none`) strictly on Training (70%), hashes and stores JSON
  parameters into the model card/artefact, replays them identically in `verify()`
  and live inference (`LabPredictor`), and applies `imbalance_strategy` (`none` /
  `class_weight` / `smote` / `undersampling`) strictly on `(X["train"], Y["train"])`.
- **Phase 3 — Fraud vs. Money Laundering (AML) Feature Engineering:**
  Removes the hardcoded `UNIT = "FRAUD"` restriction across Lab training, draft
  saving, verification, and monitoring (`ModelVersion.unit` now persists `"FRAUD"`
  or `"AML"`). Separates `FEATURE_GROUPS_BY_CONTEXT` for Fraud (per-transaction:
  ATO, velocity, novelty, amount) vs. AML (per account-week: structuring/small-amount
  share, inflow/outflow pass-through, weekly history, optional counterparty counts
  via `aml_cp_v1`), adds automatic column-aware feature group recommendations, and
  exposes context selection in `TrainingStep` plus `FRAUD`/`AML` badges on
  `ResultsStep` and `VersionCard`.
- **Phase 4 — Interactive EDA & Data Cleansing:**
  Adds column-level EDA profiling in `backend/app/ml/lab/mapping.py` (dtypes,
  missing counts & percentages, cardinality, numeric descriptive stats, top
  categorical distributions, duplicates, per-column recommendations), integrates
  imbalance diagnosis into `backend/app/ml/lab/readiness.py`, adds deterministic
  cleansing (`drop_duplicates`, `median`/`mean`/`mode`/`UNKNOWN`/`drop_rows`) with
  frozen `fitted_values` automatically replayed in `map_for_monitoring()` without
  requiring label columns, adds Alembic migration `0018_lab_eda_cleansing_context`
  (`eda_report`, `cleansing_config`, `context_type` on `lab_dataset`), exposes
  `GET /lab/datasets/{id}/eda` and `POST /lab/datasets/{id}/cleansing`, updates
  `_code_hashes()`, and renders the interactive EDA & Cleansing panel in `LabPage`.

**Verification:** 256/256 tests pass across 15 backend Lab & ML suites (including
`test_lab_context_and_eda.py`, `test_lab_preprocessing.py`, `test_lab.py`,
`test_lab_evaluation_lock.py`, `test_lab_deploy.py`, `test_behavioral_features.py`,
`test_ml_readiness.py`, `test_monitoring_alignment.py`, `test_demo_bundle.py`) on
an isolated PostgreSQL 16 cluster; Alembic `0018 -> 0017 -> 0018` round-trip passes.
Frontend `npm run test:explanations` (15/15) and `npm run build` (`tsc --noEmit &&
vite build`) pass with zero errors.

**Decisions I took myself** — AS-39 (heuristic thresholds flagged explicitly as
non-FRD/TRD): open comparison protocol (`open_comparison_v1`) exposing Val vs. Test
per algorithm per reviewer request while keeping fit/threshold selection strictly on
Train/Val; stability bands (`|ΔPR-AUC|` / `|ΔF1|` thresholds 0.05 & 0.10); imbalance
severity bands (`<1%` EXTREME, `<5%` HIGH, `<20%` MODERATE); EDA categorical missing
rule (`>=5%` recommends `UNKNOWN`, else `mode`); cap one-hot encoding at top 12
training categories; opt-in `aml_cp_v1` counterparty features so `behavioral_v1`
baseline tests remain intact; deterministic SMOTE/undersampling fallback when
`imbalanced-learn` is absent in an un-rebuilt container.
**Ringkasan capstone** — Revisi 4 fase modul ML Lab telah selesai dan terverifikasi:
split 70/15/15 dengan perbandingan langsung Validation vs. Testing serta Confusion
Matrix 2×2, pipeline preprocessing train-only dan penanganan imbalanced data (SMOTE,
Class Weight, Undersampling), pemisahan konteks fitur Fraud (per transaksi) vs. AML
(per akun-minggu) dengan rekomendasi otomatis, serta panel EDA & Data Cleansing
interaktif yang tersimpan di database dan otomatis di-replay secara identik saat
monitoring tanpa kolom label.

## 10 December — UI layout repair & end-to-end polish for mentor feedback #2 and #3

Fixes the narrow-column layout bugs reported on Entity 360 ("Temuan dan pemeriksaan")
and Case Detail ("Catatan dan bukti pemeriksaan"), and polishes the full end-to-end
investigation workflow (items #2 and #3 of §8.5) while keeping the V-TEKI navy/neutral
theme and existing workspace layout unchanged.

- **Layout repairs (Screenshots 1 & 2):** `.review-finding` is a 3-column grid
  (`44px minmax(0,1fr) auto`), so single-child items on Entity 360 and Case Detail
  were crushed into the 44 px icon column. Both surfaces now render full 3-column rows
  with icons, full-width readable content, and action/type badges (plus a defensive
  `:not(:has(.review-finding-icon))` CSS fallback, single-line status badges, spacing
  on filter bars/notice icons, and proportional button widths on full-width cards).
- **Entity 360, Graph & Screening (feedback #2):** Entity 360 adds alert expand/collapse
  (first 10 shown, full list on click) and structured linked-case cards. Graph adds
  `TRANSACTED_WITH` flow arrowheads, dense-ring label readability, clickable customer
  node links, edge amount totals, auto-selected open case for evidence capture, and
  exposes the build/refresh controls to `ROLE_ADMIN`/`ROLE_DATA_OPS`. Screening fixes
  a latent `MIN_FREQUENCY_FOR_FLAG` `NameError` when zero customers exist, separates
  dismiss/escalate/confirm rationale inputs, adds an explicit FR-501 synthetic
  declaration checkbox on Admin CSV upload, pagination, audit trail link, and graceful
  `ROLE_MANAGEMENT` handling.
- **Complete case journey, Narrative & Report Draft (feedback #2 & #3):** Case Detail
  adds a 4-step lifecycle progress bar, displays `assigned_to_email` and maker–checker
  emails, surfaces subject Entity 360 links and live FR-805 screening status warnings,
  provides an on-demand embedded relationship graph pre-targeted at the case, adds
  file-evidence upload beside text notes, polishes Narrative review/reject controls,
  and enriches the regulator report draft with maker–checker attribution and subject
  screening status (approved FR-508 vocabulary). Overview, Alert Detail, Case Queue,
  Audit Trail (all five new object types), and Guide are wired into the same flow.

**Verification:** 170/170 focused backend API/unit checks across cases, entities,
evidence, screening, graph, narrative, alerts, audit, RBAC, and health pass on an
isolated private PostgreSQL 16 cluster (plus 17/18 in `test_auth.py`, where the single
existing `samesite=strict` check reflects the untouched cross-origin `samesite=none`
setting). Frontend `npm run test:explanations` (15/15) and `npm run build` pass.
Isolated headless Chrome visual QA passes 11 desktop (1440 px) and mobile (375 px)
checkpoints with zero runtime errors, zero horizontal overflow, and verified wide
`.review-finding-main` columns (829–920 px desktop).

**Decisions I took myself** — AS-38: keep V-TEKI palette/layout intact; show 10 recent
alerts by default on Entity 360 with expand-all; load Case Detail graph on demand to
avoid spurious `GRAPH_VIEWED` audit events; include subject screening status as
sub-bullets under section 2 of the regulator report draft to preserve section numbering.
**Ringkasan capstone** — Bug tampilan sempit pada Profil Pelanggan dan Catatan Kasus
telah diperbaiki, serta seluruh alur end-to-end dari temuan, screening, graf relasi,
Entity 360, bukti, narasi AI, keputusan empat mata, hingga draf laporan regulator dan
jejak audit kini terhubung utuh tanpa mengubah tema dan tata letak website.

## 9 December — screening, relationship graph and AI narrative (mentor feedback #2)

The three domains the mentor listed as missing are built end to end, each with
its guarantees in the database and its own test file. Entity 360 and the regulator
report draft (from the earlier patch) are unchanged apart from one addition: an
approved narrative now appears in the report draft.

- **Screening (D6)** — versioned synthetic watchlist (a list without the synthetic
  declaration is refused), a screening run that only creates `POTENTIAL_MATCH`
  (database trigger), score and matched/differing attributes per result, coverage
  that reconciles exactly (`in scope = screened + not screenable`), and a human
  path: open → dismiss (names the discriminating attribute) or escalate →
  confirm. Confirmation needs a different person, attached evidence and is blocked
  by a check constraint otherwise. Submitting a case closure is refused while a
  subject has an unresolved result (FR-805).
- **Graph (D5, FR-402–404, 703)** — versioned projection (customer, account,
  device, counterparty) with an atomic active pointer, low-specificity marking for
  widely shared devices, descriptive signals, bounded deterministic traversal
  (depth ≤ 3, ≤ 300 nodes, deeper requests refused with the cap named), staleness
  banner, and capture as case evidence.
- **AI narrative (D11)** — case-scoped input package stored verbatim, a template
  provider that works offline and an optional OpenAI-compatible provider
  (`NARRATIVE_LLM_*`), a grounding checker (amounts, dates, references, names,
  citations, forbidden conclusions, screening vocabulary), approval blocked while
  flags are open, edits stored beside the generated text, and an append-only AI
  usage log that also records refusals, fallbacks and rejected drafts.

**Not built, and why** — graph edge types SHARES_PHONE, SHARES_EMAIL,
SHARES_ADDRESS and BENEFICIAL_OWNER_OF (the data model has no contact or ownership
data; three of seven edge types exist); screening threshold change through
maker-checker (FR-506, Should); the screening follow-up task queue (FR-504: a
confirmed result with no case is flagged and audited, but there is no queue screen).

**Decisions I took myself** — AS-35 a confirmation may rest only on evidence from a
case that already involves the customer, since evidence here belongs to a case.
AS-36 where the TRD would refuse a narrative for an unresolved screening result and
the FRD (FT-05) generates it stating the gap, the FRD wins. AS-37 the AI usage log
has no foreign keys, like the audit log, so demo resets cannot erase it.

## 4 December — local `.env` included in the project

Track `config/local/.env` with public demo defaults and update the README to
copy it into place on fresh installations. Verify startup, demo seed and login
from a clean volume in an isolated Docker project. The active local `.env`
remains private.

**Decisions I took myself** — AS-34 place the ready-made demo `.env` in a narrowly
allowed subdirectory. **Ringkasan capstone** — Mentor bisa menyiapkan FCIP lokal
langsung dari hasil clone.

## 4 December — local build guide for the company

The README pairs all nine demo emails with their seed password and explains
local setup, build, run, preview, alternate ports and troubleshooting. The
server-specific guide and its Compose override are retired. The environment
example describes the local setup.

An isolated Docker project passes startup, frontend build and preview, nested
SPA route loading, all nine API logins and return to development mode. Compose
configuration confirms the alternate ports and origin are aligned.

**Decisions I took myself** — AS-33 use Docker, list passwords in the account
table, and preview on the same port. **Ringkasan capstone** — Perusahaan dapat
menjalankan dan mencoba hasil build FCIP secara lokal dengan sembilan akun demo.

## 4 December — company README and deployment handoff

A short Indonesian README lists all nine demo logins, local startup and server
setup. The environment template derives the database URL and explains HTTPS
origins and secrets. Compose waits for API readiness and keeps published ports
on loopback. The server override keeps PostgreSQL private to Compose and runs
Uvicorn without reload. Seed logs omit credentials. Three assistant instruction
and handoff files are removed from Git tracking and kept as ignored local files.

Both Compose paths pass in isolated Docker installations. All nine demo logins
work with their expected roles. Repeated seed skips existing accounts. The
server health, CORS, refresh cookie headers, port bindings and static frontend
build pass. The company provides the HTTPS web server and reverse proxy.

**Decisions I took myself** — AS-32 local defaults, server override and local
retention of assistant files. **Ringkasan capstone** — Perusahaan mendapat
panduan instalasi ringkas, akun demo, dan konfigurasi server.

## 4 December — supplied company logo

Add Jevon's original white-background V-TEKI PNG, copied unchanged from Compro,
to the sidebar and desktop/mobile login via a shared CompanyLogo. FCIP remains
visible; intrinsic dimensions, meaningful alt and a proportional 80 × 60 px
contain box preserve the artwork and reserve space. No new dependency, external
asset request, backend/ML/data change or workflow change.

**Verification:** production build and 15 explanation tests pass; 64 isolated
browser checkpoints pass
(existing 62 plus two logo checks), zero runtime errors/live backend requests.
Image decode/source dimensions/proportions are checked across responsive routes.
Visually inspected sidebar, desktop login and mobile login. Historical screenshots
and the checked-in runner remain unchanged; the temporary QA derivative waits
for the drawer transition as in prior stages. No full backend suite or real-data
UAT claimed. [Checks](ui_logo_20261204_checks.json),
[preview](screenshots/logo-20261204/1440-beranda.png).

**Decisions I took myself:** AS-31 original white-background asset, self-hosted
copy, shared placements and proportional accessible image. **Ringkasan capstone:**
Identitas V-TEKI tampil pada sidebar dan halaman masuk tanpa mengubah alur FCIP.

## 1 December — demo dataset and instructions

Jevon requests demo data, steps and an explanation of Pengelolaan. Two 20,000-row
synthetic sources use the existing unchanged Lab generator with separate seeds,
accounts/IDs and chronological periods. New packaging preserves training bytes
and removes answers from monitoring; the presenter key joins one-to-one. Source
hashes, schema, mapping, chronology and no-overwrite checks protect the bundle.
CSV/ZIP remain local/ignored; reproduction commands are documented.

**Verification:** 19 focused checks pass (4 new packaging safeguards, 15 existing
generator checks). Real API rehearsal passes 18 checks on a private PostgreSQL DB:
70% TRAIN, defaults+urutan/arus, native validation AP selects LightGBM/default
threshold. 20,000 monitoring rows accepted, 0 quarantine; 194 rule/267 model alerts,
3255 flagged transactions. Synthetic reference TP 2170/FP 1085/FN 30/TN 16715 gives
P 66.67%/R 98.64%; false positives/misses remain explicit. Training/monitoring times
2.6 s/5.8 s are local measurements, not latency promises. Only the chosen final is
revealed; no tuning or new independent-final/bank-quality claim.

The [current guide](DEMO_FRESH_DATA.md) covers four roles, exact current buttons,
menu meanings and repetition/duplicate safeguards. The older guide is preserved
as a dated archive. [Checks](demo_20261201_checks.json) retain provenance and
archive hashes. No main DB reset/upload/model change, generator/shared-source
edit, frontend change, full-suite rerun or browser UAT.

**Decisions I took myself:** AS-30 separate learning/monitoring draws, separate
key, native validation selection and isolated rehearsal. **Ringkasan capstone:**
Paket data dan langkah demo tersedia; alur aplikasi berhasil diuji, termasuk
peninjauan manusia, tanpa menyembunyikan salah flag pada data simulasi.

## 1 December — V-TEKI palette and fonts, existing UI retained

Jevon supplies a screenshot and explicitly limits changes to colour and fonts.
The public V-TEKI stylesheet verifies navy #051c2c, Bodoni Moda headings and
Inter text. Self-host two Latin variable WOFF2 files with their SIL OFL texts,
use neutral surfaces/navy actions and recolour the existing login, favicon and
browser theme. Existing semantic statuses remain. No new imagery, dependency,
JSX, layout/spacing/grid/radius/breakpoint, wording, API/backend or ML/data change.

**Verification:** production build and62 fixture browser checkpoints pass;
both fonts load locally. CSS parsing confirms1,412 non-colour/non-font
declarations and selectors/media queries retain the prior values. Sixteen
selected text/control contrast pairs pass. QA covers320–1440px plus landscape/
reduced motion; screenshots contain invented fixtures and no API request reaches
the live backend. The QA harness waits for the existing menu transition before
keyboard assertions; no production focus change. No backend test rerun or live
UAT claimed. [Checks](ui_brand_20261201_checks.json),
[preview](screenshots/brand-20261201/1440-beranda.png),
[design reference](../design-system/fcip/MASTER.md).

**Decisions I took myself:** AS-29 verified reference fonts, self-hosted licensed
assets, darker muted grey for contrast and semantic colour-token substitutions.
**Ringkasan capstone:** Palet dan font diselaraskan dengan V-TEKI; UI dan logika
aplikasi tetap dipertahankan.

## 20 November — optional transaction context and offline comparison

After the research response Jevon says "oke gas". Eleven new observations in
three opt-in Lab groups add short-window activity, known-counterparty context
and incoming/outgoing flow summaries. Counterparty mapping survives monitoring;
missing cells do not become literal IDs. Equal-time/day-only uncertainty,
account/currency isolation, direction provenance and legacy arithmetic are
protected. The extension is separately versioned in the hashed vocabulary and
new code is included in protocol snapshots. UI explanations stay factual.

Four predeclared variants × three models use the unchanged 615-row source:
430 TRAIN / 92 validation / 93 unscored final. Reference/context LightGBM both
have validation TP11/FP0/FN1/TN80, precision100% on11 flags, recall91.67% of12
positives, AP0.966667. Removing channel-frequency features gives AP0.946078 vs
0.956667, but unchanged flags. ATO4/5 and VELOCITY7/7 only; no strict improvement,
new blind final or bank-effectiveness claim. One proposed probe feature has no
TRAIN support and is excluded. All candidates remain OFFLINE_DRAFT.

**Verification:** all1,071 backend tests pass, including5 slow checks, on a
verified private PostgreSQL16.15 server;428 warnings are retained. Initial new
test expectations for canonical nulls were corrected; the final full suite is
green. The private socket-only cluster stops cleanly. Twelve candidate artifacts
independently replay validation with finite scores/contributions;1,980 window
calculations match a simple causal oracle. Fifteen frontend explanation tests
and production build pass. No new browser QA/capacity/bank UAT claim.
[Technical checks](ml/transaction_context_20261120_checks.json),
[results](ml/transaction_context_20261120_results.json),
[replay](ml/transaction_context_20261120_verification.json),
[mapping and reproducible method](ML_READINESS.md). No live DB/registry access,
activation, original data/label/generator/shared-source edit or stage reorder.

**Decisions I took myself:** AS-28 opt-in versioned features, unknown/time
handling, source mapping and validation-only comparison with channel-frequency
ablation. **Ringkasan capstone:** Fitur ML dan keterlacakan bertambah, tetapi
eksperimen pada data dummy yang sama belum memperbaiki deteksi; model tidak
diaktifkan dan keterbatasan data tetap dinyatakan.

## 20 November — ML input response and delegated research

Jevon selects target option 1 (working interpretation: worth human review),
supplies a behavioural feature proposal, keeps the existing AI-generated dummy
client data and delegates research for items 4–6. [Working decisions and sources](ML_READINESS.md)
cover prediction-time context, evidence-backed review provenance and development
evaluation. PPATK/FFIEC/FINTRAC/BIS and official scikit-learn references inform the
recommendations; none supplies a universal bank acceptance percentage.

Read-only verification of the latest 615-row CSV header, saved mapping, feature
registry and existing audit confirms that recipient IDs exist in the source but
are not consumed by current Lab features, before/after balances are absent and
0/430 TRAIN rows meet the current baseline gate. No new quality result, data/
label/generator change, feature implementation, training, live DB access or
activation. Documentation consistency/local links and `git diff --check` are
the relevant checks; application tests are not rerun for prose changes.

**Decisions I took myself:** AS-27's review-worthy interpretation, unknown-aware
feature feasibility, review provenance proposal and comparative development
criteria; no guessed operational targets. **Ringkasan capstone:** Dasar keputusan
ML dijelaskan dari sumber resmi. Data dummy tetap dipakai untuk pengembangan;
flag berarti perlu ditinjau, dan pola/riwayat yang belum didukung data serta
ketiadaan pengujian final independen tetap dinyatakan sebagai keterbatasan.

## 17 November — fresh interface for first-time users

Jevon explicitly requests a complete redesign using `ui-ux-pro-max` while ML
inputs are pending. All eight existing pages now use plain Indonesian task
names, a cobalt/navy visual system and contextual help. A new `/guide` explains
the three-step journey and technical terms. Review leads with observed facts,
why flagged and human next steps; ML stories show stored indicators and unknown
history before scores. Optional details retain original codes and arithmetic.
Lab splits prepare/test from approve/use and retains forms/locks; mobile steps
expand on demand. Home, audit and login use clearer actions and recovery copy.

**Verification:** 14 explanation tests, 62 browser checkpoints (40 populated viewport/
route combinations plus interaction/empty/error checks), 11 selected contrast
pairs and frontend build pass. Browser fixtures intercept every API request;
screenshots contain invented QA data, not ML results. No backend, data, model,
threshold, activation or live DB change; no full backend rerun claimed.
[Evidence](ui_redesign_20261117_checks.json), [design decisions](../design-system/fcip/MASTER.md),
[preview](screenshots/redesign-20261117/1440-ml-explanation.png).

**Decisions I took myself:** AS-26 task-first language/navigation, grounded factor
cards, optional technical disclosures, responsive blue visual system and fixture
QA. **Ringkasan capstone:** UI/UX diperbarui agar pengguna baru dapat memahami
alasan temuan dan tindak lanjut. Angka dan hasil model tetap sama; kebutuhan
definisi target dan data review untuk tahap ML berikutnya masih menunggu.

## 17 November — first ML readiness safeguards stage

Jevon authorises readiness fixes, prioritising ML flags. Unknown nonblank labels
now fail validation instead of becoming normal; Lab mapping supports explicit
negative values with exact-binary compatibility. Invalid scores, thresholds,
artifacts and incomplete explanations fail visibly before model-score inserts.
Later same-day flags enrich an OPEN unlinked finding with audited references;
reviewed/case-linked evidence stays unchanged and new uncovered flags create a
related alert. This retains AS-15 grouping; full FR-310 hash/concurrency work remains.

The new read-only audit finds TRAIN 430/615 has **zero rows with the existing
minimum history baseline**, plus single-class channel shortcuts. It neither
fits a model nor discloses later reference outcomes. [Data findings](ml/data_readiness_20261117.json)
and [required data/target decisions](ML_READINESS.md) are recorded. No new fraud/
AML quality result, generator/shared-data change, live DB access or activation.

**Verification:** full 1,044 backend tests pass, including 5 slow, then 134 focused ML
regressions pass after the incremental-alert repair (6 new, 128 overlap):
**1,050 distinct checks** across runs. Private PostgreSQL 16.15 clusters stop cleanly;
frontend TypeScript/Vite build passes. Existing numerical/deprecation warnings
are retained; no production browser QA. [Evidence](ml/readiness_20261117_checks.json).

**Decisions I took myself:** AS-25 label compatibility and inference guards,
TRAIN-only diagnostic tool, existing-group alert evidence repair per FR-308/310,
private test DBs. **Ringkasan capstone:** Pengaman ML dan keterlacakan flag
diperbaiki; hasil belum membuktikan peningkatan akurasi fraud/AML. Pembelajaran
ulang menunggu definisi target, data sintetis yang direview dan kriteria evaluasi.
The broader readiness request and original product backlog remain unfinished.

> **12 November mentoring clarification:** Kak Gio suggests 70/15/15 development
> and final backtest plus a fundamental fraud definition. Existing 430/92/93
> training/validation/final roles already match that proposed interpretation.
> Ground truth means reference labels, not the last 15% itself. Current accuracy
> is 94.62%, precision 100%, recall 66.67% on 93 synthetic rows (five of 15 positives
> missed). Target definition, reviewer rubric and numeric acceptance criteria
> still need agreement. No new fit, relabelling, generator or DB change.
> See PROJECT_CONTEXT §22; this is a mentoring record, not a new quality result.

> **10 November team-label learning exercise:** incoming 615-row CSV/XLSX is
> reconciled with the supplied team key (73 positive/542 negative, 615 accepted).
> Jevon explicitly approves 70/15/15 chronological offline training. The source
> manifest is externally pinned, label joins are checked and notes/scenarios
> excluded from features. **25 new pure guard tests pass**, independently
> repeated without DB fixtures. This small development study is separate from
> the 250k benchmark and does not change the active model. Three native fits
> complete; validation-selected LightGBM gets TP10/FP0/FN5/TN78 on93TEST rows,
> precision100% from only10flags and recall66.67%. The final has only15positive
> rows across two families, with recipe shortcuts; no broad precision gain claim.
> [Study and interpretation](ml/team_review_20261110.md).

> **4 November repair and retraining:** **913 distinct backend checks** and the
> frontend build pass. Mapping/splits lock at first training; comparison uses
> validation and reveals one committed final choice. A separate 250k source has
> 150k actual TRAIN with low-value/benign ATO/P04/P05 coverage. On the same fresh
> 100k final, selected LightGBM P68.49%/R97.39% versus old P36.99%/R13.91%; FP
> increases 499→944, so the strict matched guard fails. Models stay offline DRAFT;
> 104/108 benign lookalike episodes are flagged. No live DB/activation or original
> generator change. [Report and evidence](ml/lab_repair_20261104.md). The preceding
> 98.56% baseline is historical and uses a different final population.

> **3 November:** detection patterns **P01 and P03–P10** are now rule-as-data like P02
> (migration 0013 seeds nine ACTIVE rules, `RUL-0003`…`RUL-0011`; templates in
> `app/services/detection/`). On the generated small profile all injected positives of P01–P10 are
> caught and none of the 42 clean-control entities is alerted. Parameter sheet for the mentor, evidence
> and limitations: [DETECTION_PATTERNS.md](DETECTION_PATTERNS.md). P11 and P12 are not built.
>
> **27 October, branch `feat/lab-deploy`:** the model lab now goes from labelled
> dataset to detection, per the mentors' 27 Oct decisions: Parquet uploads (lab
> and regular upload), reasons for every lab score, MLRO approval of lab models
> (FR-405), model alerts without a pattern rule (CF-05 answered (b); `ML_SCORE`
> switched by an MLRO), and monitoring uploads in a dataset's layout. Also fixes
> main: the two `0010` migrations left two heads (`0011_merge_lab_and_roles`).
> Details: [LAB_THIN_SLICE.md](LAB_THIN_SLICE.md), PROJECT_CONTEXT §18 and AS-12
> to AS-15.
>
> **26 October, branch `lab-thin-slice` only (fork, not `main`):** a model-lab
> prototype of the mentors' "framework" direction — upload a labelled dataset,
> map columns, choose feature groups and models (Logistic Regression, LightGBM,
> Isolation Forest), compare on a chronological test period, pick a threshold,
> save as a DRAFT `model_version`. No scoring is activated. 698 backend tests
> pass (684 + 14 new); frontend build passes. Details, demo script, decisions
> and open questions: [LAB_THIN_SLICE.md](LAB_THIN_SLICE.md). The figures in
> this file are not recounted for it.
**How to read the numbers.** Counts below are *full-equivalent* (a partial
requirement counts half). "Done" means the requirement's observable behaviour
exists in code; it does **not** mean every FRD acceptance criterion has its own
passing test. A requirement is only listed as Done if the FRD's own meaning of
that FR ID matches what was built — several IDs in the previous revision of this
file were attached to different functionality and have been corrected.
The percentage is an estimate, not a measurement; neither the FRD nor the TRD
assigns effort weights.

---

## 13 November — restrained UI refinement

Jevon asks for a more attractive UI without a flashy appearance, using
`ui-ux-pro-max`. Keep the compact copy and workflows from the clean redesign;
refine the shared tokens across all eight page types with a warm neutral
canvas, forest green accents, subtle shadows, 12 px panels and clearer type.
Use dark selected navigation and one dark transaction-volume card, retaining
actual API values and separate AML/Fraud units. Reuse the shield mark and
compact user initials. Login has a centred white desktop card and an unboxed
phone layout; model values and selected Lab steps receive clearer grouping.
No promotional text, decorative charts, external fonts or dependencies added.
All demonstration/signal captions and model interpretation remain available.

**Verification:** TypeScript/Vite build and `git diff --check` pass. Isolated
headless Chrome passes 46 route/state/viewport checks at
320/375/768/1024/1440 px, including populated, empty/error and reduced-motion
landscape states, plus eight existing interaction checks. Checks retain drawer
keyboard trapping/Escape/focus return, the 19/20-character triage boundary,
Analyst read-only view, MLRO controls, CSV selection, password visibility,
batch disclosure/value preservation, centred login, long role labels and
single-line status badges. Metric values align within each row at 320/375 px.
Zero document overflow, runtime exceptions, unknown fixture routes or non-auth
API mutations. Measured text-token contrast is at least 4.61:1, input boundary
contrast 3.30:1; selected-navigation/featured-card white text is 11.45:1.
[Screenshots and check data](screenshots/ui-refinement-20261113/checks.json).
Fixture figures are invented UI examples, not new model/application results.

The running frontend at **http://localhost:5176** serves the updated tokens;
API `http://localhost:8001/health` still returns `{"status":"ok"}`. These are
read-only live checks, not authenticated workflow UAT or a backend-suite rerun.
No API/auth/route/permission, generator, data, model or port configuration change.

**Decisions I took myself:** forest/neutral palette, stronger type, subtle
surfaces, one highlighted count, compact identity marks, phone label alignment
and a responsive login card. These are reversible UI choices recorded as AS-24
and in the [design system](../design-system/fcip/MASTER.md).
**Capstone:** Antarmuka FCIP diperhalus melalui hierarki visual, warna tenang,
dan komponen yang konsisten. Tampilan lebih menarik dan tetap ringkas;
pengujian responsif, interaksi, dan kontras dilakukan tanpa mengubah hasil
deteksi atau data aplikasi.

Local stage commit commands:

```bash
git add -- frontend/index.html frontend/public/favicon.svg frontend/src design-system/fcip/MASTER.md docs/PROJECT_CONTEXT.md docs/PROGRESS.md docs/screenshots/ui-refinement-20261113
git commit -m "style: refine FCIP with restrained forest palette and surfaces"
```

---

## 13 November — local run repair: Laravel port collision

Jevon reports Laravel's Vite landing page at FCIP's documented URL. Port and
process checks confirm the unrelated `Documents/webapp` project owns
`[::1]:5173` and `127.0.0.1:8000`, while FCIP containers also publish those
ports. Add an optional Compose override template and a gitignored local copy:
FCIP web **http://localhost:5176**, API **http://localhost:8001**, both loopback
only. Set matching `VITE_API_BASE_URL` and exact `CORS_ORIGINS`. README explains
how Compose automatically loads the local file; default team ports stay as-is.

**Verification:** installed Compose 5.5.1 successfully renders the merged
configuration with only the replacement app ports. Recreate backend/frontend
using `docker compose up -d --no-build --no-deps backend frontend`; the existing
healthy DB container/volume and both Laravel processes remain running.
FCIP HTML title and React entrypoint return successfully on 5176; the served
API client points to 8001; `/health` returns `{"status":"ok"}`. Auth-route CORS
preflight returns HTTP 200 with `Access-Control-Allow-Origin:
http://localhost:5176` and credentials enabled. No login/session creation,
upload, seed, detection, training or model activation is performed. No source
code/build dependency changed, so frontend/backend suites are not rerun for
this local Compose repair. `git diff --check` passes.

**Decisions I took myself:** preserve Laravel, choose free local ports 5176/8001,
keep override gitignored and share an optional example, preserve exact-origin
CORS and the database. AS-23 records the reversible local choice.
**Capstone:** Konflik port antara FCIP dan proyek Laravel diselesaikan dengan
konfigurasi lokal terpisah. Halaman FCIP, health API, dan koneksi CORS sudah
diverifikasi tanpa mengubah data atau model.

Local stage commit commands:

```bash
git add -- .gitignore README.md docker-compose.override.example.yml docs/PROJECT_CONTEXT.md docs/PROGRESS.md
git commit -m "fix: isolate local FCIP ports from Laravel"
```

---

## 13 November — clean UI and shorter operational copy

Jevon requests `ui-ux-pro-max` and a clean interface without ornaments or
unnecessary explanations. All eight page types now use light navigation,
single-line menu labels, flat panels and shorter headings. Login is one centred
form; optional batch metadata uses a native disclosure. Remove promotional
copy, repeated descriptions and decorative icon blocks; simplify the Lab
progress list while retaining its seven steps and evaluation/approval controls.
Full signal captions stay by results; the unchanged demonstration caption is
plain text in the shared footer (FR-406 / BR-406.1, TRD §10.6, FRD L-01; prior
PDF verification in PROJECT_CONTEXT §13). Alert status labels stay on one line.

**Verification:** TypeScript/Vite production build and `git diff --check` pass.
Isolated headless Chrome passes 46 page/state/viewport checks at
320/375/768/1024/1440 px, including empty/error and reduced-motion landscape.
Checks also cover drawer keyboard trapping/Escape/focus return, Triage's 19/20
character boundary, Analyst read-only view, MLRO approval-control rendering,
CSV selection, password visibility, centred login, long role labels, complete
status badges and batch-detail disclosure with value preservation. Zero
document overflows, runtime exceptions, unknown fixture routes or non-auth API
mutations. Measured text-token contrast is at least 5.26:1; input borders vs
white are 3.31:1. All API requests are fulfilled with fixtures or blocked.
The first visual pass exposed a stale login width override and wrapping status
labels; both are corrected and checked again. This is UI verification, not
fresh backend UAT or a model evaluation; no backend suite rerun is claimed.
[Screenshots and check data](screenshots/ui-clean-20261113/checks.json).

**Decisions I took myself:** white 224 px navigation, 360 px centred login,
flat 8 px panels, teal functional accent, no new dependencies; optional metadata
behind a native disclosure; complete specification captions rendered as plain
text. These reversible presentation choices are recorded as AS-22 and in the
[design system](../design-system/fcip/MASTER.md). No API/auth/permissions,
model policy/results, generator, shared dataset or database change.

**Capstone:** Antarmuka FCIP disederhanakan agar navigasi, data, dan tindakan
utama lebih mudah ditemukan. Dekorasi dan penjelasan berulang dikurangi;
informasi validasi, satuan skor, dan batas interpretasi model tetap tersedia.
Pengujian responsif dan interaksi memakai fixture terisolasi, tanpa mengubah
hasil deteksi atau data aplikasi.

Stage commit commands (local only; Jevon handles pushes):

```bash
git add -- frontend/src design-system/fcip/MASTER.md docs/PROJECT_CONTEXT.md docs/PROGRESS.md docs/screenshots/ui-clean-20261113
git commit -m "style: simplify FCIP interface and reduce visual clutter"
```

---

## 12 November — frontend UI redesign

Jevon requests `ui-ux-pro-max`; the existing React 18/TypeScript/Vite frontend
and four CSS files are analysed, then the design plan is explained before edits.
All eight page types share navy/teal tokens, clearer typography, panel/table/form
styles and responsive navigation. The alert-detail grid conflict at 1024 px and
narrow Lab action overflow are fixed. No API, auth, business logic, model, DB,
generator, shared dataset or dependency change. AS-21 records visual choices;
[design system](../design-system/fcip/MASTER.md) is the maintained reference.

**Verification:** TypeScript/Vite build and `git diff --check` pass. An isolated
headless Chrome run passes 46 page/state/viewport checks at 320/375/768/1024/1440
px, including empty/error states and reduced-motion landscape. Drawer focus,
Shift+Tab trap, Escape/focus return, MLRO control rendering, 19/20-character
Triage validation, Analyst read-only review, CSV selection and password toggle
also pass. Zero document overflows, runtime exceptions or unknown fixture
routes; no non-auth API mutation is sent. Text-token contrast is 4.84:1 or
higher for the measured pairs; input border vs white is 3.13:1. This is fixture
UI QA, not fresh live-backend UAT, model evaluation or a backend-suite rerun.
[Screenshots and check data](screenshots/ui-redesign-20261112/checks.json).

**Decisions I took myself:** navy/teal light workspace; system fonts/no new
packages; common semantic tokens; two metric columns below 1200 px; retain
complete tables inside local scroll containers and existing workflows.
**Capstone:** Antarmuka FCIP diperbarui dengan design system konsisten dan
responsif. Pengujian tampilan dan interaksi memakai data tiruan terisolasi,
tanpa mengubah fungsi deteksi, autentikasi, model, atau data aplikasi.

---

## Where we are

| Dimension | Built | % |
|---|---|---|
| Functional requirements (full-equivalent) | ~22 of 120 (16 done + 12 partial at half credit) | ~18% |
| Detection patterns implemented as app rules | 10 of 12 (P01–P10; P11 needs the graph, P12 the screening engine) | 83% |
| Database tables | ~20 of ~90 | ~22% |
| API route handlers (all routers, incl. auth/health) | ~34, against ~80 in the TRD catalogue | not comparable 1:1 |
| RBAC roles defined | 9 of 9 | 100% (definition only — see D15) |
| NFRs proven by measurement | 3 of 18 | 17% |
| Demo-relevant UAT scenarios runnable end to end | 3 of 15 (UAT-01, 04, 05 are plausible; others blocked) | ~20% |

**Test status (be precise about what was verified):**
- On 4 November, **887 regular + 5 slow checks pass** on private PostgreSQL16.15
  clusters. The temporary servers are stopped; no live app DB is accessed.
- One later generator compatibility check and 20 new repair-audit guards also
  pass. Latest independent focused run: 35 passing generator/audit checks.
  **913 distinct checks** in total; overlapping reruns are not double-counted.
- Frontend `npm run build` passes (TypeScript and Vite production build).
- Full commands, runtimes, warnings, environment setup correction and log hashes
  are in [technical evidence](ml/lab_repair_20261104_checks.json).
- Passing tests do not establish crime/AML accuracy. Evaluation/mapping and
  monitoring alignment gaps listed in the old audit are repaired; investigation
  workflow gaps remain. Audit models stay offline DRAFT; current live
  registry state was not queried. Production browser QA was not rerun.

---

## Requirement status

### Done (behaviour matches the FRD meaning of the ID)

| FR | What works |
|---|---|
| FR-101 | Ingestion batch registration — `BAT-` sequence, SHA-256 checksum, duplicate file for same (source, business date) → `409` |
| FR-102 | Record validation against schema and business rules, quarantine |
| FR-105 | Per-batch processing log with end-of-batch reconciliation |
| FR-307 | Entity-level aggregation window reproducible from stored bounds |
| FR-308 | Reason code and contributing factors on every alert |
| FR-601 | Filterable, paged alert queue |
| FR-602 | Full alert detail with explanation payload |
| FR-603 | Alert assignment with audit event |
| FR-604 | Disposition with mandatory reason (≥ 20 chars) |
| FR-605 | Escalate alert for investigation |
| FR-608 | Link alert to a case |
| FR-801 | Create case from an escalated alert |
| FR-813 | Evidence immutability enforced by database trigger, SHA-256 hash |
| FR-1101 | Authentication — argon2id, JWT, rotating refresh cookie, idle/absolute timeout, lockout |
| FR-1104 | Immutable audit events written in the business transaction |
| FR-1105 | Audit search and CSV export, export itself audited |

### Partial (exists, but a named part of the FR is missing)

| FR | Built | Missing |
|---|---|---|
| FR-301 | Rule list and detail (read) | Creating a draft rule, reason-code uniqueness, plain-language description guard |
| FR-302 | Immutable versions viewable | New version created on change; `RULE_VERSION_IMMUTABLE` error; version diff |
| FR-303 | Simulation endpoint | Not verified against ACs: 7-day freshness guard, ≤ 6-month period, overlap report, sample of 20 |
| FR-306 / 309 / 310 | Detection run for P01–P10 (+ ML rule DRAFT); structural no-write role; a re-run raises nothing new | P11/P12; suppression counters and priority scoring (FR-311) incomplete |
| FR-612 | Related-alert context partly shown | Case history and false-positive-in-30-days context |
| FR-804 | Case transitions `OPEN → IN_PROGRESS → PENDING_CLOSURE → CLOSED` | FRD vocabulary (`IN_INVESTIGATION`, `PENDING_DECISION`, `PENDING_APPROVAL`, `RETURNED_FOR_REWORK`, `APPROVED_CLOSED`); reopen flow |
| FR-808 | Case queue and assignment | Case detail completeness, SLA status, unauthorised-URL behaviour |
| FR-811 | Upload of evidence with hash and size check | MIME/magic-byte allow-list verification, mandatory description, synthetic-content confirmation, MinIO storage (currently an internal `evidence://` reference) |
| FR-814 | Maker submits closure with a reason | Decision type, reasons that reference evidence items, completeness check (FR-805) |
| FR-815 | Checker approve/reject; maker ≠ checker checked in application code | `403 SEGREGATION_OF_DUTIES_VIOLATION`, DENIED audit event, database CHECK, routing of `DRAFT_REPORT_RECOMMENDED` to MLRO only |
| FR-1103 | Nine roles defined, `require_role` on endpoints | Deny-by-default startup assertion, generated role × endpoint × state matrix test, object-level access |

### Previously listed as complete but not built (corrected 27 Oct)

| Previous claim | Reality |
|---|---|
| FR-708 "Evidence attachment" | FR-708 is capture of an investigation view (timeline/graph/Entity 360) as evidence. Only file upload (FR-811) exists |
| FR-816 "Checker approval or rejection" | FR-816 is the approval queue and workload view. Approve/reject is FR-815; the queue is not built |
| "GATE 3 unblocked" | Gate 3 requires the full chain to a decision with SM-06 green. Screening, decision types, narrative and several guards are absent |

---

## Built since the last progress report

### 10 November — supplied team labels prepared and used offline

All 615 ID/account joins preserve supplied labels:73positive/542negative, zero loss.
Jevon approves70/15/15 before fits; source/code/mapping/model hashes seal before
selected-only TEST. Three candidates fit; validation AP selects LightGBM.
TEST93rows:TP10/FP0/FN5/TN78, P100%/R66.67%; only10flags and15positive targets.
STRUCTURING3/6, VELOCITY7/9; no positive ATO/MULE/DORMANT TEST coverage.
25 new pure guard tests pass, independently repeated; no full-suite rerun claimed.
Original files/old benchmarks/active models stay unchanged; no DB access.
**Own decisions:** AS-20, including user-approved label source and temporal split.
**Capstone:** Label tim sudah dipakai untuk latihan; hasil kecil belum membuktikan
presisi produksi atau cakupan seluruh pola. [Report](ml/team_review_20261110.md).

### 4 November — evaluation lock, coverage retraining and monitoring repair

913 distinct tests and frontend build pass; private test databases stop cleanly.
Mapping/share and complete availability groups lock; one candidate/threshold
commits before final TEST reveal, including concurrent/duplicate-upload guards.
New separate source250k → TRAIN150k; all ATO/P04/P05 positive/benign/low slices.
Three native fits, hashes frozen before final100k; selected LightGBM P68.49%,
R97.39%, TP2052/FP944/FN55/TN96949; low-value recall97.86% across all patterns.
Matched old model P36.99%/R13.91%, FP499: strict FP guard fails; benign episodes
flagged104/108. CLI/Lab run P01–P10; retired/suspended scores make no new alerts.
**Own decisions:** AS-17–19. **Capstone:** Cakupan membaik, tetapi lookalike sah
masih sulit dibedakan; model offline, tanpa klaim AML. [Report](ml/lab_repair_20261104.md).

### 4 November — historical baseline application and model quality test

843 existing tests + 18 new audit checks pass, plus frontend build. An unchanged
Lab fit uses 100k source rows; a frozen later 100k synthetic draw has 98,346 valid
rows. Selected LightGBM P98.56%/R89.38%, FP25/FN203, but ATO 78/234 and P05 0/25.
Post-final diagnosis finds TRAIN positives only P04; aggregate metrics mask gaps.
Small ≤IDR78,189 catches 17/18 positives, all P04. No production/generator/DB change.
**Own decisions:** AS-16 records native defaults, fresh frozen draw, amount-only
diagnostic, unsupported-slice honesty and isolated PostgreSQL verification.
**Capstone:** Tes teknis lulus, tetapi cakupan ATO/P05 belum baik; hasil hanya
simulasi dan model audit tetap offline. [Full report](ml/current_quality_20261104.md).

### 3 November — Patterns P01 and P03–P10 as rule-as-data

- **Templates** `p01_large_txn`, `p03_rapid_movement`, `p04_high_velocity`, `p05_dormant_reactivation`,
  `p06_round_amounts`, `p07_sudden_spike`, `p08_high_risk_geo`, `p09_shared_device`,
  `p10_unusual_merchant`, on a shared module (`common.py`: one read of the transactions per run, typed
  candidates, one alert-creating run) and a `registry.py` that the run and simulation endpoints use.
- **Migration 0013** seeds nine rules as ACTIVE with the FRD §8 defaults, with the same documented
  maker-checker bypass as P02 (audit event `RULE_SEEDED_ACTIVE`). The values are proposals, not decisions
  (MQ-01, MQ-02 still open): see the parameter sheet in [DETECTION_PATTERNS.md](DETECTION_PATTERNS.md).
- **Endpoints:** `POST /detection/run` now runs every rule pattern; `POST /detection/patterns/{code}/run`
  runs one. Simulation (`/rules/{ref}/versions/{v}/simulate`) works for every new pattern; it also no
  longer fails when the data has a single instant.
- **Tests:** `tests/test_detection_patterns.py` (69 tests: positive, look-alike negative, boundary,
  explanation, not-enough-data per pattern, plus run, idempotency, endpoints and simulation).
- **Evidence (generated small profile, synthetic):** injected positives caught P01 3/3, P02 2/2, P03 2/2,
  P04 3/3, P05 2/2, P06 2/2, P07 2/2, P08 2/2, P09 10/10, P10 2/2; 0 of 42 control entities alerted; all ten
  patterns run in about 2 seconds on 20,458 transactions. Reproduce with
  `python -m app.scripts.evaluate_patterns --raw-dir <dataset>`.
- **Open findings:** alert volume for P01 (161), P07 (48) and P10 (46) is far above what the labelled
  scenarios explain: needs a simulation review with the mentor before the defaults are accepted.
  Performance at 420k transactions has not been measured (T-PERF-04). P09 and P10 cannot yet use
  household context or merchant age (reported as `DATA_UNAVAILABLE`).

### 27 October — Investigation chain skeleton (partial; GATE 3 not reached)

- **Roles:** `ROLE_SENIOR_INVESTIGATOR`, `ROLE_MLRO`, `ROLE_AUDITOR`, `ROLE_MANAGEMENT`,
  `ROLE_ADMIN` added (enum, migration 0010, frontend types, seed logins). The roles
  exist; the FRD §4.2 permission matrix is not yet fully enforced or tested.
- **Alert assignment (FR-603):** `POST /alerts/{id}/assign` with audit event.
- **Case queue and transitions (FR-808 partial, FR-804 partial):** `GET /cases`,
  `POST /cases/{id}/start`, `/assign`, `/submit-closure`, `/approve-closure`, `/reject-closure`.
- **Evidence (FR-811 partial, FR-813):** insert-only table with trigger, SHA-256 hash,
  upload and list endpoints; mutation of closed cases rejected.
- **Maker-checker on case closure (FR-814/815 partial):** closing requires a second user;
  self-approval is refused in application code with HTTP 409.
- **Rules API (FR-301/302 read-only, FR-303 simulation):** `GET /rules`, `GET /rules/{ref}`,
  version read, `POST /rules/{ref}/versions/{v}/simulate`. No create, submit, approve or activate.

**Known divergences from the FRD/TRD introduced or left open here:**
1. State vocabulary: alerts use `OPEN/DISPOSED/ESCALATED` (contract has 10 states);
   cases use `OPEN/IN_PROGRESS/PENDING_CLOSURE/CLOSED/REOPENED/ESCALATED/REFERRED`
   (contract has 7 different states). The `CaseStatus` docstring says "all seven FRD
   states", which is not accurate. Evidence types also differ from FRD §5.10.
2. Closure is not guarded by the completeness check (evidence present, alerts
   dispositioned, screening resolved), so a case with no evidence can be submitted.
3. Segregation of duties is enforced in application code only, returns 409, and does
   not write a DENIED audit event.
4. Minimum reason length for closure is 10 characters (own decision); the FRD universal
   rule is 20.

**Own decisions:**
1. Evidence URI scheme `evidence://{case_id}/{sha256}` until MinIO is wired.
2. Closure/rejection reason minimum 10 characters (conflicts with FRD §5 universal rule — to be aligned).
3. Alert assignment restricted to roles with analytical/investigative scope.

**Ringkasan capstone (Indonesia):**
Pada 27 Oktober 2026, kerangka rantai investigasi dibangun: sembilan role didefinisikan,
antrean dan transisi case, penugasan alert, unggah evidence dengan hash SHA-256 dan
trigger imutabilitas, serta persetujuan penutupan case oleh orang kedua. Pekerjaan ini
masih parsial: kosakata state belum sesuai kontrak FRD/TRD, pemeriksaan kelengkapan case,
jenis keputusan dan penegakan pemisahan tugas di level database belum ada, sehingga
GATE 3 belum tercapai. Pattern deteksi baru 1 dari 12. Tes inti aplikasi (203) lulus;
angka suite penuh perlu diverifikasi ulang.

## Per domain

Percentages are rough, based on the status tables above.

| Domain | % | Note |
|---|---|---|
| D1 Ingestion | ~40% | Batch, checksum, log, reconciliation done. DQ metrics (FR-108), late-arrival (FR-106), reprocessing (FR-107) not built |
| D2 Entity Resolution | 0% | `customer_id` still stands in for `entity_id` |
| D3 Risk Scoring | 0% | |
| D4 Rules Engine + Detection | ~50% | P01–P10 as data with simulation; no create/submit/approve (FR-301/304); P11, P12 missing; priority scoring open |
| D5 Anomaly + Graph | ~5% | ML signal shown on alerts (supervised, DRAFT); graph and FR-401 baseline not in the app |
| D6 Screening | 0% | Generator produces watchlist; no engine, no review flow |
| D7 Alert & Triage | ~45% | Strongest domain; state vocabulary still narrower than contract; no SLA, bulk, reopen |
| D8 Entity 360 / Timeline / Graph | ~2% | |
| D9 Case Management | ~30% | Create, queue, assign, transitions; notes, completeness check, merge, reopen missing |
| D10 Evidence + Maker-Checker | ~25% | Upload, hash, immutability; capture of views, decision types, SoD error/audit missing |
| D11 AI Narrative | 0% | |
| D12 Regulator Reporting | 0% | |
| D13 Rule/Model Monitoring | 0% | |
| D14 Dashboards | ~3% | Overview only |
| D15 Governance/RBAC/Audit | ~45% | Roles, audit, auth done; deny-by-default assertion, role matrix tests, config governance missing |

---

## Against the 16-week backlog (FRD §14.3)

Calendar position is about **week 8 of 16** (handoff dated 7 October = week 5; verify the
project start date). Feature freeze (Gate 5) is week 14, so roughly six weeks remain.

| Gate | Status |
|---|---|
| GATE 1 (week 4) — FRD v1.0 frozen, integration contract signed | **Not formally closed.** FRD still v0.9, MQ-01…MQ-10 unanswered, A/B split never happened |
| GATE 2 (week 7) — first real alert in the queue | Reached (P02) |
| GATE 3 (week 10) — chain ingestion → alert → case → decision, SM-06 green | **Not reached.** Missing: decision types, completeness check, screening, narrative |
| GATE 4+ | Not started |

---

## Next (priority order)

**Current authorised ML track:** the 4 November repair/retraining stage is
complete; its final is exposed and cannot support tuning plus a new unseen-test
claim. Next, review false positives/legitimate controls and the desired
precision/recall tradeoff with the mentor. More dummy volume cannot reveal
unobserved intent. The separate AML account-week Lab remains a subsequent stage.
The original product backlog below remains in its existing order.

0. **Mentor, this week (no code):** written answers to MQ-01, MQ-02, MQ-04, MQ-05, CF-01;
   a one-page parameter sheet for the 12 patterns (default value, keep/change column); ruling on the
   A/B split and a cut list for the 84 Must requirements (FRD §14.6 C2).
1. **Align state vocabulary** to TRD §17.2 (alert, case, evidence, decision types) with migration and tests.
2. **Complete the decision workflow:** decision type, evidence-referencing rationale, completeness
   check returning all unmet conditions at once, `403 SEGREGATION_OF_DUTIES_VIOLATION` + DENIED audit,
   database CHECK `checker_id <> maker_id`.
3. ~~Patterns P01, P03–P10 as rule-as-data~~ — done 3 November. Remaining: review alert volume with the
   mentor, measure on the `full` profile, make recall/control an automated test.
4. **Rule maker-checker** (FR-301 create, FR-304, FR-305), MLRO as checker.
5. **Entity 360 and timeline** with evidence capture (FR-701, 702, 708).
6. **Screening engine + minimal entity resolution** (P12, SM-06 database guarantees).
7. **AI narrative, template provider first**, then grounding check and usage log.
8. **Draft report and watermarked export** (FR-911…914).
9. **DQ metrics, rule metrics, basic dashboards** (FR-108, 1001, 1011–1013).
10. Risk scoring (minimal), P11/graph — cut first if time runs out.

**Governance:** CF-05(b) was answered on 27 October, as relayed by Michael;
MLRO approval and the model-alert switch govern activation. This offline stage
does not activate models. Written confirmation of proposed RC-ML-01/severity
and the remaining product defaults is still advisable.

---

## Still open

- **MQ-01…MQ-10** unanswered past their week-3 deadline (DEP-11). MQ-02's default is already
  implemented in P02; the other answer means redesigning the detector.
- **CF-01** (TRD §1.5) open; CF-05(b) answered 27 October, see AS-15.
- **The A/B split never happened.** FRD §13, TRD §17, interfaces I-01…I-11 and Gate 1 have no counterparty.
- **FRD §14.6 C2** ("the Must set is achievable") has never been ticked.
- **ML quality gate unmet:** historical AML account-window precision 0.677%.
  New transaction coverage improves but lookalike discrimination is weak and
  the matched FP guard fails; new research models remain offline DRAFT.
- **State vocabulary divergence** (see 27 October entry) — needs a decision: align to contract, or
  record a documented ADR and get mentor sign-off.
- **TRD §11.1 vs §11.5:** "~600" vs 820 entity-resolution duplicates; generator follows §11.5.
- **UAT-12:** one correlation ID from batch to report is not well defined because an alert's window can
  span several batches; batch and alert currently chain separately.
- **Deployment verification:** current backend checks use private PostgreSQL16.15;
  no live Compose migration, deployment or browser QA is claimed.

---

## Earlier progress entries

### 20 October — full-network benchmarks and human-review readiness

AML retains all 885,744 edges and evaluates 27 complete scenarios, but account-window
precision remains 0.677%. A separate public FRAUD benchmark raises matched final
precision 1.09%→2.02% while missing one extra positive (66→65); strict coverage
fails, including low amounts. Six forests fit without targets; no final retuning.
A blinded offline page and import workflow prepare 300 cases; all are PENDING.
**254 focused checks pass**, 95 new; historical 52/35/17 protected hashes match.
**Own decisions:** AS-11 records public-source/peer/chronology choices, strict
guards, disclosed integrity corrections and unknown human/crime outcomes.
**Capstone:** Evaluasi dan alat review siap; peningkatan precision belum memenuhi
syarat recall dan semua model tetap DRAFT. [Evidence](ml/precision_20261020.md).

### 16 October — source-cadence repair and recall-preserving follow-up

All five authorised steps are complete: validation audit, new source-cadence
generator, grouped selection, six target-free fits and fresh frozen final,
plus a separate published sender–receiver AML benchmark. Generated 1M/200k/200k
rows; no alternative passes the coverage/workload guard, so both retain the
reference. Final simulated precision/recall: AML **0.96%/67.36%**, FRAUD
**3.01%/57.69%**; quality remains inadequate. **159 focused checks pass**;
35 new and 52 prior frozen hashes match. No app/DB/promotion changes.
**Own decisions:** AS-10 records the new generator, relative-view experiment,
three parent groups, strict fallback and disclosed external graph exclusions.
**Capstone:** Evaluasi lebih ketat, tetapi belum ada model lebih baik; data
tanpa fakta pembeda tidak bisa memastikan fraud. [Full evidence](ml/robustness_20261016.md).

### 16 October — controlled retraining and fresh final simulation

Jevon approved the proposed source-only/mixed training comparison, comparable
validation, feature repair, frozen selection, new final test and report. The
new offline runner fits **16 models** and evaluates **64 model/threshold
options** across AML and FRAUD. The original full mixed models reproduce
15 October's model text byte-for-byte. Original source-only models mark almost
all generated validation rows as outliers; simply removing dummy data does
not resolve the gap between observed-source and simulator populations.

The separate research representation uses a supported minimum-30-observation
reference with complete timestamp-boundary ties, calendar-day exposure and
the 30-observation/30-observed-day gate. It excludes explicit clock/history-age
risk inputs. Equal-origin sampling is a separate fit arm performed after
complete histories are built. Existing source, generator, datasets and models
are unchanged. No target enters fitting/preprocessing; synthetic validation
labels select candidates under the predeclared F1/coverage/review-load rule
(AS-09). This is label-informed selection of unsupervised estimators.

After frozen selection/code/model/input hashes, **200,000 fresh final rows**
are generated with seed `2026101601`. Both reference and selected candidates
are scored on that same draw. AML precision **3.52% → 9.38%**, recall
**63.79% → 38.79%**; FRAUD precision **3.28% → 6.71%**, recall
**22.56% → 22.98%**. AML retains only 45/74 reference detections, so the 80%
validation-coverage safeguard fails to generalize. FRAUD's point recall change
is inconclusive under paired source-parent intervals. These are synthetic
scenario metrics; the source has no verified fraud targets. Known source
parents, repeated validation and remaining generator shortcuts limit claims.

**Outcome: partial research improvement, no promotion.** Every new model stays
offline DRAFT; research cards cannot silently replace the app serving contract.
No registry, database, UI, P02 or CF-05 change occurs. No configuration is tuned
after the new final draw. [Report, exact counts and limitations](ml/retraining_20261016.md),
compact JSON evidence and a CSV of all validation options are under `docs/ml/`.

**Verification:** 20 feature, 14 workflow and 8 integrity checks pass, plus
62 related existing pure ML tests. Initial/manifest/frozen hashes verify before
and after selection/final evaluation. Tests cover strict target separation,
ancestry, source metrics staying null, guarded candidate selection, symmetric
same-time history, before-fit/during-fit tamper refusal and fresh-test ordering.
The pre-existing full app test results above remain historical; app modules
and frontend were not changed in this stage.

**Decisions taken independently for Jevon to check:** preserve generator and
old evidence; separate portable observation-reference features; explicit origin
balancing and threshold grid; research-only 80% reference coverage constraint;
parent-cluster uncertainty; preserve negative final findings and keep DRAFT.
These defaults are not FRD thresholds, model approval or mentor ratification.
Commit/push remain with Jevon.

**Ringkasan capstone (Indonesia):** Eksperimen membandingkan training tanpa
label menggunakan sumber saja, campuran sumber-simulasi, dan sampling asal
yang seimbang. Sebanyak 16 model dilatih dan dipilih menggunakan validasi
sintetis dengan aturan yang ditetapkan sebelumnya. Pengujian baru 200 ribu
transaksi setelah pembekuan model menunjukkan presisi meningkat, tetapi
cakupan AML menurun dan kemampuan deteksi fraud nyata belum dapat dibuktikan.
Seluruh kandidat dipertahankan sebagai DRAFT serta tidak diaktifkan di aplikasi.

### 14–15 October — source-based data replacement and reusable unsupervised flow

Jevon authorised replacing all old dummy corpora with varied source-conditioned
simulation and a reusable structure/normalization engine, then confirmed USD
and unsupervised learning. This supersedes the old supervised/data-freeze
instruction for this work; CF-05 remains open. Details, specification references
and assumptions AS-07/08 are in `PROJECT_CONTEXT.md` §14. The supplied source
has 50,000 unlabeled observations; publisher/augmentation lineage is unverified,
87.5% are date-only, and the source timezone is unknown.

Implemented canonical profiles, validation/quarantine/provenance, available-history
features, source-account partitions before augmentation, label-free Isolation
Forest fitting, immutable JSON models/cards and matching app scoring. Generated
**1,000,000 train + 200,000 validation + 200,000 final-test transactions**; final
test is created after both model/card hashes freeze. Fit also includes 35,662
original source-training observations. Evaluation-only stress sidecars and raw
identifiers never become fitting targets/features. Complete-record web CSV
splitting stays below the existing 50 MiB cap. Observed context survives upload;
USD is never converted to IDR. This is reusable configured infrastructure,
not automatic understanding of arbitrary source semantics or full AutoML.

**Quality result:** final synthetic precision/recall is AML **3.13% / 62.28%**,
Fraud **2.25% / 18.64%**, small-amount Fraud **2.48% / 32.76%**. Source holdout
flag loads are AML 42.22% and Fraud 92.16%; no source fraud precision is
measurable without verified labels. Three further validation-only prototypes
also failed to establish an adequate precision/recall tradeoff and were not
promoted or tested on the final holdout. The exact USD83.44 small-slice boundary
reporting fix is documented; it changes no model, data, scores or thresholds.
[Evaluation and evidence](ml/behavioral_evaluation_20261015.md).

Removed 154 old generated files (780,744,721 bytes) and cleared dataset tables
in ten explicitly named local demo/test DBs, preserving users/sessions, previous
audit, rules, models and simulation evidence, with appended reset audit events.
Source CSV/archive, private backups and Git history remain. Regression corpora
are generated temporarily by tests; the 29-row legacy contract fixture is
test-only. The live demo now has **0 transactions / 0 quarantine / 0 alerts**,
800 new account proxies and four existing users. Old supervised models are
audited **RETIRED**; new `aml_if_v1`/`fraud_if_v1` remain **DRAFT**. No model is
ACTIVE. `ML_SCORE` remains DRAFT and P02 remains IDR-only. The UI states these
lifecycle/currency limits and shows separate synthetic validation diagnostics.

**Verification:** a real isolated endpoint upload accepted 200,000 rows,
quarantined 0, preserved observed metadata and matched offline flags exactly
(2,270 AML / 16,336 Fraud) in 62.48 seconds locally. Its new-data QA database is
retained; it did not upload into the live demo. Full/focused/host regular checks,
all five slow checks, production frontend build and whitespace checks pass.
Guarded browser checks pass eight Data Ops/Triage × Overview/Model signals ×
1440/390 px combinations: lifecycle, validation values, role controls and no
overflow; no operational mutations or browser exceptions.
An additional 63 focused API checks pass after propagating observed timestamp
precision/timezone knowledge to transaction/evidence lists and the latest
summary; date-only data no longer appears with an invented midnight/local offset.
[Manual upload guide](DEMO_FRESH_DATA.md) and [engine guide](ML_DATA_ENGINE.md)
identify the ready 38,293,500-byte CSV and the DRAFT scoring limitation.

**Decisions taken independently for Jevon to check:** explicit canonical
profiles; anonymous account proxies; validated JSON forest storage;
median-replacement score explanations; bounded complete-record upload files;
portable regression fixtures and preservation-checked cleanup; keep poor models
DRAFT and retire withdrawn legacy scoring. Recipe/default numbers are recorded
experimental assumptions, not specification thresholds or approved prevalence.
No new approval, external crime label, FX assumption, CF-05 decision or automatic
commit/push was inferred. Engineering/data replacement is complete; reliable
high-precision financial-crime detection is **not achieved**.

**Ringkasan capstone (Indonesia):** Pengembangan menambahkan engine standardisasi
data yang dapat digunakan ulang, fitur perilaku berdasarkan riwayat yang tersedia,
dan training Isolation Forest tanpa label. Sebanyak 1,4 juta transaksi simulasi
dibagi untuk training, validasi, dan pengujian baru setelah model dibekukan.
Pengujian upload 200 ribu transaksi berhasil serta konsisten dengan skor offline.
Namun presisi skenario sintetis masih rendah dan dataset sumber tidak memiliki
label fraud terverifikasi. Model baru dipertahankan sebagai DRAFT; hasil ini belum
membuktikan kemampuan deteksi fraud atau pencucian uang pada data nyata.

### 7 October — production UI makeover

Jevon authorised "make over ui nya". The existing login, sidebar workspace,
Overview, alert/case review, model flags and audit are redesigned for desktop
and mobile. CSV selection/drop/preflight, actual batch feedback, manual
detection, paged alert results, searchable transactions, model explanations
and audit filters/export use the existing APIs. AML entity-weeks and Fraud
transactions stay separate; FR-406/synthetic notices and role guards remain.
No backend, generator, shared dataset, model, threshold or CF-05 change.

**Verification:** `npm run build` (TypeScript + Vite) and `git diff --check`
passed. Scripted Playwright checks passed: 64 mocked-empty role/route/width
combinations and 24 populated route/width combinations, at 320/390/768/1440
px, with no whole-page overflow. Real alert pages 25/25/6, status reset,
model tabs/search/keyboard contributions, CSV multipart/preflight and pending
locks, filter/loading consistency, login deep links and audit offset clamping
passed. On the isolated clone, trimmed 19/20-character reason checks, Triage
escalate/false-positive, Investigator case creation, audit chain and CSV export
passed. Upload/detection feedback checks use mocked responses; actual Full
endpoint/scoring parity is the preceding stage's verification, not a new run.
No permanent frontend test suite was added and backend tests were not rerun.

**Decisions taken independently for Jevon to check:** light/navy design and
sidebar; SVG icons without added dependencies; 25-row transaction/alert and
50-row model/audit pages; keyboard focus and responsive scrolling; matching
CSV preflight and applied-filter behaviour (AS-06, presentation choices,
not specification/model values). Commit and push remain with Jevon.

**QA incident:** a failed interception sent `qa-transactions.csv` to the live
demo at 15:15:37 WIB, creating `BAT-000002` with **0 accepted / 3 quarantine**.
It remains recorded, and Jevon was informed. His existing part-1 upload and
37-alert detection run were retained; the demo was not reset. All subsequent
mutation checks use isolated frontend :5174/API :8001 and a QA clone, with
live API requests blocked. Exact batch/correlation IDs and the partial-history
scoring limitation are recorded in `PROJECT_CONTEXT.md` §13 and
`DEMO_FRESH_DATA.md`.

Visual evidence: [login](screenshots/ui-makeover-login.png),
[populated Overview](screenshots/ui-makeover-overview.png), and
[mobile alert queue](screenshots/ui-makeover-alert-mobile.png). Populated
screenshots show the isolated Full-dataset QA clone, not the live demo.

**Capstone summary (Indonesian, ready to paste):**
Pada 7 Oktober 2026, antarmuka FCIP diperbarui dengan workspace berbasis
sidebar, dashboard menggunakan angka aktual, upload CSV dengan hasil
validasi batch, serta halaman alert, case, sinyal model dan audit yang
responsif. Unit entity-week AML dan transaksi Fraud tetap dipisahkan.
Keputusan alert tetap oleh Triage, dan sinyal model tetap mendukung
investigasi selama CF-05 belum disetujui. Generator, data bersama, model dan
threshold tidak berubah. Insiden tes berupa tiga baris quarantine tanpa
transaksi diterima dicatat; tes operasi selanjutnya memakai lingkungan QA
terpisah. Perubahan tampilan tidak menambah jumlah kebutuhan fungsional
atau menjadi bukti kinerja model pada data nyata.

### 7 October — clean demo and fresh Full files for manual upload

Jevon requested zero operational data and newly generated hundreds of
thousands of rows using the existing tested template. The app now uses the
separate `fcip_demo_s20261007` database; original `fcip` remains intact and
has a private dump/config backup. Transactions, quarantine, batches, alerts,
cases and ML scores start at zero. Master data is ready: 11,200 customers,
13,455 accounts, 1,500 merchants and 11,932 devices. Existing users/passwords
were preserved, and both trained models registered with unchanged thresholds
and the already documented approval bypass. P02 ACTIVE; `ML_SCORE` DRAFT.

Fresh Full seed 20261007 was generated on 7 October, after model fit, with
unchanged generator 1.4.0 and reference date 2026-09-30: **421,746 rows**.
`app.scripts.prepare_upload_csv` reuses the manifest check and bridge
projection, preserving row order, defects and duplicates. It publishes two
verified CSV parts (313,720 / 108,026 rows), each below the existing 50 MiB
upload cap, plus a provenance/count/hash manifest. Ground truth is excluded.
Upload both parts before detection: existing scores are immutable.

**Verification:** on a separate database, both actual upload endpoints
completed: 412,364 accepted, 9,382 quarantined (3,190 invalid, 4,182 duplicate,
2,010 unknown-account rows). Every accepted transaction and all master
attributes matched the offline dataset. Detection raised 58 P02 alerts;
AML scored 147,931 entity-weeks / flagged 1,933, Fraud scored 412,364
transactions / flagged 4,346. Triage false-positive/escalate passed;
Data Ops disposition was denied (403). The full technical check took
113.56 seconds, without populating the live demo. All four actual logins
and browser checks passed. Five new adapter tests cover byte boundaries,
Unicode/quoted newlines, cross-part duplicates, defects, safe refusal and
complete Small ingestion parity; 411 regular tests pass. Existing dependency
warnings remain. Practical steps and rollback: `docs/DEMO_FRESH_DATA.md`.

**Post-fit quality evaluation:** the unchanged models were evaluated against
the fresh seed's offline labels, without `--train` or threshold tuning.
Owned scenario recall: AML 517/517 (100%), Fraud 153/155 (98.71%; P05 misses
2/40). Unit precision/recall: AML 98.50%/98.42%, Fraud 98.79%/98.44%.
Both fresh control cohorts have 0/830 entities flagged; look-alike errors
remain, and AML flags 396/401 excluded P11 sender participants. All ten
model/reference checksums stayed unchanged. Offline flags exactly match the
upload run. Same-generator synthetic testing does not establish real-world
performance or erase the older holdout's errors. Report:
`docs/ml/evaluation_manual_s20261007.md`.

**Decisions taken independently:** use a separate reversible demo database;
preserve master data and existing logins; use a new seed with the same Full
preset; split by complete CSV records under the current cap; verify on an
isolated database. No generator, shared Tiny/Small, threshold or CF-05 change.
Jevon receives the exact commit commands and executes commit/push himself.

**Capstone summary (Indonesian, ready to paste):**
Pada 7 Oktober 2026, dataset sintetis baru berisi 421.746 transaksi dibuat
setelah training menggunakan generator 1.4.0 dan format yang telah diuji.
Database demo dipisahkan agar pengujian manual dimulai dari nol tanpa
menghapus data lama. Dua CSV siap unggah diverifikasi melalui endpoint:
412.364 transaksi diterima, 9.382 dikarantina, dan input fitur sama dengan
loader offline. Deteksi menghasilkan 58 alert P02 serta 1.933 sinyal
entity-week AML dan 4.346 sinyal transaksi Fraud. Keputusan alert tetap oleh
Triage; sinyal model belum menjadi alert sendiri selama CF-05 belum disetujui.
Evaluasi label baru menghasilkan recall skenario AML 100% dan Fraud 98,71%
pada threshold tetap, dengan kesalahan pada look-alike dan dua skenario P05.
411 tes reguler lulus; hasil sintetis bukan bukti kinerja pada transaksi nyata.

### 7 October — upload-to-results mockup for mentor review

Jevon approved the mockup stage. `docs/mockups/fcip-upload-results.html`
contains the interactive design; `fcip-upload-results-preview.html` is the
self-contained browser preview. The journey covers simulated package upload,
validation/scoring progress, dashboard, a rule-alert queue, model-only
signals, alert explanation, triage decisions and case creation. Scores,
charts and detail fixtures are labelled illustrative; the Small ingestion
counts use the earlier measured run. See `docs/mockups/README.md` for sources
and review steps. This is a design proposal, not production implementation.

**Decisions taken independently:** keep rule alerts separate from DRAFT
model-only signals; apply business-domain filters only to known rule patterns;
show the distribution of stored signals rather than imply all scores were
stored; preserve different AML/Fraud units; simulate the combined processing
journey for review; retain role restrictions, permanent captions and human
decisions. CF-05, model thresholds, generator and shared datasets are unchanged.

**Verification:** browser interaction and responsive-layout checks passed;
the standalone preview works offline and delayed saved-state echoes do not
override current navigation. `docs/mockups/build_preview.py` rebuilds the
preview from its source using only Python's standard library;
the production baseline passed 406 regular backend tests, all 5 slow tests,
and frontend typecheck/build before the mockup. Numerical comparator and
dependency warnings were emitted. At mockup completion, direct browser
verification of the production ML UI was still outstanding; the mockup check
does not replace the later clean-demo and endpoint checks above.

**ML volume rechecked against local artefacts:** training 421,282 source /
412,015 accepted transactions; separate test holdout 421,456 / 412,160.
Fraud fit uses 314,013 transactions; AML fit 113,340 entity-week units.
Both datasets were generated before fit, with the test holdout evaluated
afterwards; 20261001 is a seed, not a generation date. A requirement for a
test dataset generated strictly after fit would need an additional run.
No new training, evaluation or dataset generation was performed in this stage.

**Capstone summary (Indonesian, ready to paste):**
Pada 7 Oktober 2026, prototipe interaktif alur unggah data, dashboard,
antrean alert, dan tinjauan analis disiapkan untuk pembahasan dengan mentor.
Prototipe membedakan alert berbasis rule dari sinyal model, mempertahankan
keputusan oleh manusia, serta memberi label data sintetis dan angka ilustratif.
Artefak ML diverifikasi memakai 421.282 transaksi sumber untuk training dan
421.456 transaksi untuk pengujian terpisah. Dataset pengujian dibuat sebelum
fit tetapi baru dievaluasi setelah training; hasilnya belum membuktikan kinerja
pada transaksi nyata. Prototipe belum menambah kebutuhan fungsional yang
diimplementasikan. Jevon menerima perintah commit dan menjalankan commit/push.

### 6 October — ML stage 4: the models inside the app

`POST /detection/run` (the Overview button) runs every ACTIVE rule and then
every ACTIVE model version; scores show as a *Model score* column in the alert
queue, a *Model signals* section on each alert (with FR-406's fixed notice and
the strongest named features), and a new *Model flags* page. Underneath:
the transaction contract carries type, country, merchant, device and source
status, merchants and devices are master data (migration 0007); model
versions are stored immutable with the TRD §10.5 envelope and scores
insert-only (migration 0008); the `ML_SCORE` rule (RUL-0002) is seeded DRAFT,
so no alert comes from a score until the mentor confirms CF-05 (b) in
writing. Full test seed loaded by script (`--ingest`): 412,160 rows, one run
in 44 s, and the app flags exactly the units the models flag offline (1,975
entity-weeks, 4,339 transactions). Models registered ACTIVE without
maker-checker, a documented bypass like RUL-0001's.

### 30 September — ML stage 3: evaluation on the unseen test seed

`app/ml/evaluate.py`, report in `docs/ml/evaluation_v1.md`. LightGBM recall
100% (AML, 529 labels) and 99% (Fraud, 155), but the FRD rules reach the same
recall on this generator; the model's gain is precision (7 vs 231 look-alike
labels flagged for AML, background 0.2 vs 28.8 entity-weeks a week). Left out
of training, distinctive patterns are not found (P02, P06, P10, P04, P05
0–13%): the models learn the typologies they are given. The Fraud model flags
one control-clean entity on the test seed (fails T-DET-CONTROL-01); the AML
model flags 389/390 P11 senders; the TRD's unsupervised anomaly score detects
almost nothing (AP 0.04). Stage 4 waits for Jevon and the mentor.

### 30 September — ML stage 2: labels and training

Labels (`app/ml/labels.py`), two LightGBM models (AML per entity-week, Fraud
per transaction) with logistic regression, the FRD default rules and the TRD
§10.2 anomaly score as comparators, a scenario-level validation split, a
threshold that flags no control-clean entity, a ten-shuffle canary, and model
cards with the TRD §10.5 envelope. Validation AP 0.998 (AML) and 0.997
(Fraud), against 0.44/0.56 for the rules and 0.04/0.14 for the anomaly score.
Near-perfect on synthetic data is a warning, tested in stage 3. LightGBM and
scikit-learn added; `libgomp1` in the Dockerfile (tests train inside the
container). 391 passed on the host, 390 + 1 skipped (docs outside the mount)
in Docker.

### 30 September — feature set fs_v2 (before training)

P10's ticket test now compares a merchant's average ticket with the median
ticket of its MCC over the training data (`TICKET_MULTIPLE_R30D`, assumption
AS-04), stored as the versioned artefact `mcc_ticket_ref_v1` and used as it is
for the test set and live scoring. fs_v1 divided by the declared band's
midpoint, so high-ticket categories looked 3x over band while behaving
normally. On the training seed: ordinary business-weeks over 3x 5.9% → 0.0%,
background P10 fires 9 → 0, positives 38/45 and look-alikes 21/25 unchanged.

### 30 September — generator 1.4.0: the population as TRD §11.2 describes it

Every behavioural statement in TRD §11.2 was measured on the training seed and
fixed where it deviated, so 1.4.0 is the last generator change before
training (table with before/after figures in PROJECT_CONTEXT §8). Activity was
flat (every entity ~40 rows; the busiest 10% held 16%) and is now heavy-tailed
within the same TRD §11.1 total (retail median 16, p99 179, busiest 10% hold
40%; merchants 3.6x retail). Top-ups are incoming and round, bills outgoing,
each to the customer's own one or two accounts and one to three billers.
Merchants settle weekly (none before), are paid within their declared hours
at tickets around their MCC's (24% of business-weeks were 3x off their band,
now 6%, all of it fs_v1's band midpoint), by a payer base that exists from day
one. P10's minimum of 30 transactions in 30 days is met in 14% of
business-months (0.4% before). Every look-alike now resembles its pattern
(school fees, payroll, seasonal trader, family handset, B2B supplier and the
rest; seven were generic transfers), and boundary cases sit on each pattern's
own threshold (they were three IDR 100M deposits everywhere). Also fixed: late
arrivals backdated before the period, dormancy scenarios with no prior
activity. **0 audit flags on five seeds**, Tiny and Small refreshed; ML datasets
regenerated: training 421,282 transactions, test 421,456, 754 positive
entities each. Small through the real API: 20,916 read, 20,458 accepted, 458
quarantined; P02 2/2 positives, 0/2 look-alikes, 0/42 control. Rows without a
baseline: Fraud 64.5% → 42.9%, AML 70–76% → 67–72% (reported as a limitation
in stage 3). Pending at the stage-2 gate: fs_v2 with an MCC category reference.

### 30 September — ML feature library fs_v1 (stage 1b)

The inputs of both models, in `backend/app/ml/`. **AML**: one row per entity
and calendar week, 57 features (volume, P02 band incl. rolling 7-day clusters
that straddle two weeks, pass-through, velocity, dormancy, round amounts, value
spikes, geography, shared devices, merchant tickets, funnels, FR-401 baseline
deviations, novelty, data availability). **Fraud**: one row per transaction,
33 features (amount against the entity's own past, including a count-based
baseline that survives a dormancy; velocity in 1h and 24h; first use of a
device, counterparty or merchant; device tenure; dormancy gap). Parameters are
locked with their FRD source. Tested: no ground-truth file is read, no
identifier or smuggled column changes a value, no feature reads the future,
one entity alone equals its batch rows, and the rows are exactly what
ingestion accepts. Short history leaves baseline and novelty features empty
rather than misleading. Full training profile: 197,903 + 396,788 rows in ~46 s.

### 30 September — generator 1.3.0: counterparties as TRD §11.2 describes them

1.2.0 still drew a fresh random counterparty for every row, against TRD §11.2
("transfer ke sekumpulan counterparty kecil yang stabil" for retail, "basis
pembayar yang luas" for business), so every payment went to someone new and
the takeover signal "a recipient never paid before" meant nothing. Now retail
customers pay 3–8 regulars and 4–10 usual merchants, businesses have a broad
payer base, and a first-time counterparty stays ordinary: 25% of individual
and 30% of business payments, against 100% for ATO. The audit gained that
view and found three more recipe traces on the way (P05's dormancy erasing its
own history, P09/P11 borrowing a bystander's device, P07 repeating one amount
all week), all fixed. **0 flags on five seeds**; 1.1.0 has 38. ML datasets
regenerated: training 405,945 transactions, test 407,088, 754 positive
entities each. Small through the real API: 20,799 read, 20,344 accepted, 455
quarantined; P02 2/2 positives, 0/2 look-alikes, 0/42 control.

### 30 September — generator 1.2.0: scenarios without recipe traces, ATO, ML datasets

**The problem.** Compared column by column with ordinary traffic, 1.1.0's
scenarios carried traces of *how* they were generated: rows without a device
in 33 of 38 scenario groups (59.2% of all positive rows vs 5.0% in
background), P04's merchant payments without a merchant, P03's credits all at
09:xx. A model trained on that data learns the recipe, not the behaviour.

**The check is automatic now.** `audit_scenario_artefacts.py` compares every
raw transaction column between each scenario group and background, and flags
a difference beyond sampling noise that is not part of the pattern's
definition. 1.1.0: 36 flags. 1.2.0: **0**, on the training seed, the test
seed and three more. The audit is itself tested both ways (it catches rows
stripped of their device; it passes a random background sample).

**What changed.** Scenario rows carry the entity's own device and the
non-quarantining defects; every party has its own device and ~120 are shared,
as TRD §11.1 says (1.1.0 shared thousands at random); 15% of customers change
phones; scenario dates and hours follow background; three look-alikes that
contradicted their own notes now match them. New: the **ATO** scenario (60 at
full) with 30 look-alikes that carry at most two of its three signals, and
`label_transactions.csv`, per-row ground truth for the Fraud model.

**ML datasets.** Training: full profile, seed 20260923, 403,557 transactions,
749 positive entities. Test: full profile, seed 20261001, 407,812
transactions, 744 positive entities. Not committed; regenerated in ~6 s.
Shared Tiny and Small refreshed to 1.2.0. Small through the real API: 20,541
read, 20,086 accepted, 455 quarantined; P02 catches 2/2 positives, 0/2
look-alikes, 0/42 control.

### 29 September — rules as data, stages 1–2 (FR-301 … FR-303, partial)

**Schema (migration 0005).** `rule`, `rule_version` and `simulation_result`.
The database itself guarantees what FR-302 and BR-302.1 require: a version's
content never changes in any state (only `state` does, and an ACTIVE version
can only be suspended or retired), no version is ever deleted, an ACTIVE reason
code is unique, and reason code, severity and description are never blank.
All seven rule states exist, so FR-304/305 need no migration. Severity is the
FRD §8.0 scale (CRITICAL/HIGH/MEDIUM/LOW).

**P02 is now data (migration 0006).** Its parameters left the Python code and
became RUL-0001 v1 — exactly the former constants, and reason code
`RC-STRUCT-01` / severity `HIGH` as FRD §8.2 specifies. The detector reads the
ACTIVE version from the database; every alert records the version that raised
it; the alert detail page shows the rule's description verbatim (FR-301 AC3,
BR-301.2). The seed is written straight as ACTIVE, **bypassing maker-checker**
until FR-304 and `ROLE_MLRO` exist, and says so in the version itself and in
an audit event. All 250 earlier tests still pass with unchanged expectations.

**Stages 3–4 (rule endpoints, simulation) deferred** by the mentor's ML
directive — see `PROJECT_CONTEXT.md` §11.

### 29 September — shared datasets refreshed, Full no longer in git

`backend/sample_data/Tiny` and `Small` regenerated with generator 1.1.0; `Full`
removed from the repository (reproducible from the seed in ~6 s, and ~85 MB of
history per change). The bridge's `--shared` now covers Tiny and Small only.
A new test requires the shared copies to match the current generator byte for
byte, so changing the generator without refreshing them fails — it fails
against the old PR #1 data, as intended. Through the real API the refreshed
`Small` gives 20,509 read · 20,058 accepted · 451 quarantined, 2 P02 alerts
(2/2 positives, 0/2 look-alikes, 0/42 control), no entity with two labels.

### 28 September — shared datasets, generator 1.1.0, custom scale

**Shared datasets (PR #1).** A teammate committed `backend/sample_data/Tiny`,
`Small` and `Full`. They are byte-for-byte generator 1.0.0 output at seed
20260923 (12/12 files identical per profile when that version is re-run) —
produced before the §11.2 population fix, so they still carry the business
cohort at ~27% and, on `Full`, 20 entities labelled both positive and
look-alike. No schema change was needed; the app now loads them directly:

- `load_raw_dataset.py --shared tiny|small|full`
- **Manifest checks before parsing** (TRD §6.1): refused unless declared
  synthetic (FR-501) and every file matches its SHA-256 — the guard for data
  anyone can edit in git
- Provenance printed; a warning when another generator version produced it
- The bridge's projection is gitignored, so loading never dirties the repo

Through the real API, `Small` gives 20,182 read · 19,751 accepted · 431
quarantined, and 3 P02 alerts: 2/2 positives, 0/2 look-alikes, 0/42 control,
plus one cross-pattern hit on a P08 positive.

**Generator 1.1.0.** The population fix changed the output for the same seed
without bumping the version, so two different datasets both claimed "1.0.0".
TRD §11.7 makes the version what tells datasets apart; it is now 1.1.0.

**Custom scale — `--target-transactions N`.** For the office's request of a
100,000-transaction dataset. Every volume derives from N by the full profile's
ratio; the row count is calibrated to land exactly on N using unlabelled
parties only; each pattern is floored at 5 scenarios; minimum target 20,000.
The presets are byte-for-byte unaffected (14/14 files per profile checked).

Measured at 100,000: **generated in 1.4 s**, exactly 100,000 transactions
(96,781 generated + 3,219 calibrated), 2,381 customers, 286 business customers,
3,202 accounts, 357 merchants, 2,381 devices, 595 watchlist, 688 labels. Only
the 12 boundary cases needed the floor (1 → 5). Through the real API: 97,691
accepted · 2,309 quarantined · 16 P02 alerts — 11/11 positives, 0/11
look-alikes, 0/198 control, 5 cross-pattern hits on P07/P08 positives.

---

### Ingestion batch + processing log (FR-101, FR-105)
Every upload now runs inside a registered batch. Batch status reflects what
actually happened: `COMPLETED`, `NEEDS_REVIEW` (reconciliation mismatch, TRD
C-02), or `FAILED` (structural failure, zero rows loaded, TRD C-01). The batch
row is committed **before** parsing so a failed batch stays visible rather than
disappearing with the rollback. `processing_log` carries an identity `seq`
column because Postgres `now()` is transaction-start time and would otherwise
leave the log in arbitrary order.

New endpoints: `GET /ingestion/batches`, `GET /ingestion/batches/{id}`.

### Audit trail (FR-1104, FR-1105)
Audit coverage went from 2 object types to 5 — added `BATCH`, `DETECTION_RUN`
and `AUDIT_EXPORT`. Every detection run is now audited even when it raises
nothing, so "ran and found nothing" stays distinguishable from "never ran".

New endpoints: `GET /audit` (filters: correlation_id, object_type, object_id,
actor_email, date range), `GET /audit/export` (CSV). Results are ordered
oldest-first so a correlation_id search reads as the chain in order (NFR-13).

**UAT-12 is now demonstrable in one click** — correlation IDs on alert and case
detail deep-link into the filtered audit trail. New `/audit` page in the UI.

### Synthetic raw dataset — DEP-01 (TRD §6.1, §11)
The full banking source schema: **8 CSV files + manifest**, not the narrow
transaction CSV the skeleton ingests.

`customers.csv` (20 cols) · `business_customers.csv` (16) ·
`beneficial_owners.csv` · `accounts.csv` · `merchants.csv` (MCC, expected
bands) · `devices.csv` · `transactions.csv` (16) · `watchlist.csv` ·
`manifest.json` (per-file SHA-256, `synthetic_declaration: true`) ·
`labels.csv` · `data_dictionary.md` · `scenario_catalogue.md` ·
`generation_report.json` · `seeds.json`

Three profiles: `tiny` 1% (CI), `small` 5% (default), `full` 100%.
Full profile: **407,019 transactions in 6 seconds**, every volume inside the
TRD §11.1 target bands.

Five properties that make it usable as evidence rather than just volume:

1. **Deterministic** — same seed reproduces every file byte-for-byte (T-GEN-01). Without it no detection metric is reproducible
2. **Provably synthetic but structurally correct** — NIK-shaped IDs encoding gender the real way (female birth day +40), on province prefix `99` which is never issued; `+62899` phone block; RFC 5737 IP ranges
3. **Labelled** — all 12 patterns get injected positives, behavioural look-alikes and exact-threshold boundary cases, each writing a row to `labels.csv` with entity, window and expected reason code. Each entity carries at most one label, and the control cohort is never touched
4. **Population mix held exactly** (TRD §11.2) — retail 62 / business 18 / control 8 / edge 8 / injected 4, as exact counts at every scale
5. **Deliberately defective** — 12 defect types at controlled rates (TRD §11.4), so the quality pipeline has real work to do

Plus the entity-resolution population per TRD §11.5: five constructions, each
stating what resolution must do with it.

`load_raw_dataset.py` bridges it into the skeleton and **prints which columns it
could not carry across** (merchant, device, IP, source status, business date,
transaction type) — that gap is the distance to the full pipeline, reported
rather than hidden.

**Verified end-to-end through the real API on the `small` profile:**
20,509 rows read · 20,058 accepted · 451 quarantined across every defect type.
P02 then raises exactly 2 alerts: it catches **2/2** injected positives, fires
on **0/2** labelled look-alikes, and raises **nothing** on the 42-entity
control cohort (FRD §8.14).

On the `full` profile, checked offline against the generated files: 45/45
positives, 0/30 look-alikes, 0/830 control entities — plus 17 cross-pattern
hits on entities labelled P07 or P08, whose values step into P02's band. Those
are genuinely suspicious entities, not false positives on clean ones.

---
