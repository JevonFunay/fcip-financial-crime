# FCIP — Project Context

**Read this first.** It is the complete working context for the Financial Crime
Intelligence Platform capstone: what the project is, what the spec demands, what
is actually built, what is deliberately not built, and what is still undecided.

Last updated: **4 December 2026** · latest scope estimate in
[PROGRESS.md](PROGRESS.md) is roughly 20% (3 November; not recounted by this audit).

**Current handoff:** §18–30, [the Lab guide](LAB_THIN_SLICE.md) and
[PROGRESS.md](PROGRESS.md) describe the current application after the team's
27 October/3 November work: nine roles, model approval and monitoring, and
P01–P10 app rules. CF-05(b) is recorded as answered; an MLRO controls model
alerts. Historical statements below about absent roles, pending CF-05 and
only P02 are not the current application capability. Actual live model state
was not queried by the 4 November verification.

The [10 November team-label exercise](ml/team_review_20261110.md) is a separate
small development study. Jevon supplied 615 synthetic transactions and clarified
that the separate answer key contains the team's manual flags. All615 labels
join exactly (73 positive/542 negative); he explicitly approved chronological
70/15/15 offline training. It does not replace the250k benchmark or activate a
model. AS-20 records the approved scope and source-provenance limitations.

**12 November mentoring update:** Jevon relays Kak Gio's suggested 70% training,
15% development testing and 15% final backtest, plus the need for a fundamental
fraud definition. §22 records the proposed interpretation and unresolved target/
acceptance criteria. Existing 70/15/15 results are preserved; no new training,
generator, label, threshold or model-state change follows from this discussion.

**17 November readiness improvements:** Jevon authorises fixing the identified
gaps, prioritising ML flags, and asks what supporting data is needed. §23 and
[ML_READINESS.md](ML_READINESS.md) describe the label/inference safeguards and
development-data audit. Target definition and new reviewed data remain pending;
there is no new research training, fraud/AML performance claim or activation.

**17 November interface redesign:** while the ML target/review data is pending,
Jevon explicitly requests a fresh novice-friendly UI/UX using `ui-ux-pro-max`.
§24 and [the design system](../design-system/fcip/MASTER.md) describe the new
Indonesian task-based interface, grounded explanations and searchable guide.
This is a presentation stage; the outstanding ML decisions above remain open.

**20 November ML input response:** Jevon selects answer `1` (interpreted as a
review-worthy target), supplies a pattern/feature proposal, keeps the existing
AI-generated dummy client data and delegates research/recommendations for
prediction-time context, review provenance and evaluation (items 4–6 in
[ML_READINESS.md](ML_READINESS.md)). AS-27 and §25 record the working choices.
Missing observations/reviews and an independent final remain evidence gaps;
no new feature implementation, training, source/label change or activation.

**20 November implementation after "oke gas":** §26 and
[ML_READINESS.md](ML_READINESS.md) describe 11 optional transaction-context
observations and a new validation-only comparison on the unchanged 615-row
source. Native validation catches remain 11/12 positives with FP0, equal to the
reference; no strict detection improvement or activation. All 12 offline
candidate artifacts reproduce validation scores/explanations. The probe amount-
jump feature has no TRAIN support and is excluded. AS-28 records implementation
choices; no new final, generator/shared-data change or stage reorder.

**1 December palette/font alignment:** Jevon supplies a V-TEKI screenshot and
explicitly requests preserving the current UI while changing only colours/fonts.
§27, AS-29 and the [design system](../design-system/fcip/MASTER.md) record the
navy/neutral palette and self-hosted Bodoni Moda/Inter families verified from
V-TEKI's public stylesheet. Layout, copy, controls, frontend application logic
and ML/data/backend remain unchanged. [Checks](ui_brand_20261201_checks.json)
record CSS scope, contrast, font loading and isolated browser QA.

**4 December company logo:** Jevon supplies the company logo folder. §29 and
AS-31 record using the original V-TEKI white-background PNG in the sidebar and
both responsive login identity slots, retaining FCIP. The image is served locally
with reserved dimensions and accessible text; no application/ML behaviour changes.

**1 December demo dataset and instructions:** Jevon explicitly asks for new
demo data, steps and an explanation of the Pengelolaan menu. §28 and AS-30
record two separate 20,000-row synthetic draws made with the existing unchanged
Lab generator. A packager preserves training bytes and separates monitoring
observations from the presenter key. [Current demo guide](DEMO_FRESH_DATA.md)
replaces the historical USD instructions, retained in a dated archive. Real API
rehearsal passes on a private DB only; no live model/data is changed. Monitoring
reference precision 66.67%/recall 98.64% is a synthetic demo result, not bank quality.

The [4 November Lab repair](ml/lab_repair_20261104.md) passes 913 distinct backend
checks and the frontend build. It fixes evaluation/mapping leakage, adds a
separate 250k-row coverage source (150k actual TRAIN), fits three candidates and
aligns P01–P10/ACTIVE-only monitoring. On the same new 100k final, selected
LightGBM P68.49%/R97.39% versus pinned old model P36.99%/R13.91%; FP rises
499→944 and benign lookalike flags remain high. The strict matched guard fails;
models stay offline DRAFT. No live DB, model activation or enterprise-generator
change. AML account-week Lab is a later stage. See §20 and AS-17–19.

The preceding [4 November baseline audit](ml/current_quality_20261104.md) passes all
843 existing backend checks, 18 new audit checks and the frontend build.
Fresh offline Lab LightGBM precision/recall is 98.56%/89.38%, but ATO recall
is 33.33% and P05 0%. TRAIN has no positive ATO/P05 examples. These are
same-generator synthetic results, not real-crime or AML accuracy; the audit
does not promote, register or activate any model. That historical run requires
0382821's source archive; its percentage is not comparable across final datasets.

**Historical research handoff, 14–20 October:** §14–17 and [ML_DATA_ENGINE.md](ML_DATA_ENGINE.md) supersede
the old dataset/training instructions below. The USD pipeline is unsupervised;
the initial replacement verified 1,400,000 generated rows and an actual
200,000-row upload (§14). The new offline follow-up creates another 1,400,000
research rows (§16). Model quality is inadequate: both app versions remain **DRAFT**,
both old supervised versions are **RETIRED**, and no model is ACTIVE in the
live demo. The first 16 October offline retraining improves synthetic precision
but loses AML coverage (§15). The subsequent source-cadence follow-up (§16)
finds no alternative retaining coverage/workload, so both units fall back to
the reference; synthetic precision remains poor. All candidates stay DRAFT.
Do not read the historical supervised results as current quality.

The 20 October follow-up (§17) retains full AML graphs, evaluates a separate
public FRAUD source and prepares 300 blinded human-review cases. FRAUD precision
improves against its matched reference but loses one additional positive and
fails the strict final guard. AML quality remains poor; reviews are all PENDING.
All new models remain offline DRAFT.

---

## 1. What this is

A **Financial Crime Intelligence Platform (FCIP)** — an AML/transaction-monitoring
system built as a university capstone (UKDW × V-TEKI). The fictional client is
"PT Nusantara Digital Payment", an Indonesian digital wallet. New generated
data is synthetic. Since Jevon's 14 October directive, a downloaded public
transaction dataset also supplies reference observations; its publisher,
licence and claimed simulation/augmentation ancestry have not been independently
verified. It is not evidence of real fraud. The platform takes no action on
real money and has no regulator transmission path.

The platform is **advisory only**. Four hard stop-lines run through the entire
spec and must never be crossed:

| Stage | Stops at |
|---|---|
| Detection | an **alert** (a hypothesis), never an action on a transaction |
| Screening | a **potential match**, never a confirmed match — only a human confirms |
| AI | a **draft**, never usable output before a human approves |
| Reporting | an **internal document**, never a transmission path to a regulator |

### Who is building it

Nominally a team of three, split into Group A (detection engine) and Group B
(investigation UI). **In practice one person — Jevon — is building the entire
stack solo**: backend, database, and frontend. See §8 for why this matters.

---

## 2. The specification

Two Indonesian-language PDFs in `docs/`, both still **v0.9 DRAFT**:

- `FRD_ID_Financial Crime Intelligence Platform.docx.pdf` — 167 pages
- `TRD_ID_Financial Crime Intelligence Platform.docx.pdf` — 116 pages

The TRD states it "sits under FRD v1.0". **The FRD has not been frozen to v1.0
yet** (it needs mentor sign-off, see §8), so the build is technically running
against a draft.

### Total scope — the denominator for any progress figure

| Source | Scope |
|---|---|
| FRD §6 | **120 functional requirements** — 84 Must / 29 Should / 7 Could, across 15 domains D1–D15 |
| FRD §8 | **12 detection patterns** P01–P12 |
| FRD §14.1 | **18 business NFRs** |
| FRD §4.1 | **11 personas**, 9 `ROLE_*` values |
| FRD §14.4 | **15 UAT scenarios** |
| FRD §14.3 | **16-week backlog, 6 integration gates** |
| TRD §4 | **30 components** C-01…C-30 |
| TRD §18.6 | **~90 tables** across 6 schemas (`raw`/`core`/`detect`/`invest`/`gov`/`meta`) |
| TRD §18.7 | **80 endpoints** — A1–A36, B1–B35, S1–S9 |
| TRD §1.3 | 12 ADRs |
| TRD §17.3 | 11 A↔B interfaces I-01…I-11, frozen at the Week-4 gate |

The PDFs have no text layer tooling installed. To extract them again:
`python3 -m venv venv && venv/bin/pip install pypdf`, then read page by page.

### Domain map (FRD §6)

| Domain | Owner in spec | Subject |
|---|---|---|
| D1 | A | Ingestion and data quality |
| D2 | A | Entity resolution |
| D3 | A | Customer and merchant risk scoring |
| D4 | A | Transaction monitoring and AML rules engine |
| D5 | A | Anomaly signals and graph |
| D6 | A engine / B UI | Watchlist / sanctions / PEP screening |
| D7 | B | Alert management and triage |
| D8 | B | Entity 360, timeline, graph investigation |
| D9 | B | Case management |
| D10 | B | Evidence and maker-checker decisions |
| D11 | B | AI narrative assistance |
| D12 | B | Regulator reporting support |
| D13 | A | Rule and model performance monitoring |
| D14 | B | Dashboards and reporting |
| D15 | Joint | Governance, RBAC, audit, administration |

---

## 3. Current progress: ~17%

Roughly **10%** counting functional requirements alone; **~17%** weighting the
foundation work already done. Neither document assigns effort weights, so the
percentage is an estimate — the counts underneath it are not.

| Dimension | Built | % |
|---|---|---|
| FR (full-equivalent) | ~16 of 120 | 13% |
| FR priority **Must** only | ~15 of 84 | 18% |
| Detection patterns | 1 of 12 (P02) | 8% |
| Database tables | 19 of ~90 | 21% |
| API endpoints | 20 of 80 | 25% |
| RBAC roles | 4 of 9 | 44% |
| NFRs proven by measurement | 3 of 18 | 17% |
| TRD components | ~6 full + ~5 partial of 30 | ~25% |

**Preceding app baseline: 492 regular backend tests pass** (485 in the full Docker run, three new
dataset-reset checks, one new amount-boundary check and two added source-clock
cases in focused runs, plus the container-excluded documentation
check on the host). The five slow checks also pass. Frontend TypeScript/Vite
build passes; historical browser evidence for the UI refresh is in §13.
The new actual 200,000-row ingestion/scoring parity check is isolated from
the live demo and is technical evidence, not approval of model quality (§14).
The 16 October offline research stage adds 42 passing checks and reruns 62
related pure ML checks (104 focused checks across runs); it does not claim a
new full app-suite or frontend run (§15).

### Per domain

| Domain | State |
|---|---|
| D1 Ingestion (10 FR) | **~40%** — batch registration, checksum, validation, quarantine, processing log, reconciliation all work. Missing: DQ metrics, reprocessing, late-arrival handling, source configuration |
| D2 Entity Resolution (6) | **0%** — `customer_id` stands in for `entity_id` |
| D3 Risk Scoring (7) | **0%** |
| D4 Rules Engine + Detection (12) | **~26%** — FR-307/308 solid. Rules are data: `rule`/`rule_version`/`simulation_result` tables with DB-enforced immutability, P02 is RUL-0001 v1 and every alert names its version (FR-301/302 partial). No rule endpoints, no simulation yet (deferred, §11), no maker-checker, no priority scoring |
| D5 Anomaly + Graph (6) | **0%** |
| D6 Screening (8) | **0%** |
| D7 Alert & Triage (12) | **~35%** — strongest domain. Queue, detail, disposition, escalate, case linking. Missing: assignment, SLA, bulk, reopen, export |
| D8 Entity 360 / Timeline / Graph (9) | **~2%** |
| D9 Case Management (8) | **~14%** — create from alert, detail. No lifecycle transitions, no notes, no queue |
| D10 Evidence + Maker-Checker (8) | **0%** |
| D11 AI Narrative (6) | **0%** |
| D12 Regulator Reporting (6) | **0%** |
| D13 Rule/Model Monitoring (6) | **0%** |
| D14 Dashboards (6) | **~3%** — `/overview` is count tiles, not FR-1011 dashboards |
| D15 Governance/RBAC/Audit (10) | **~40%** — auth strong, audit search/export done. Missing: user management, config versioning, SoD reporting |

### Against the 16-week backlog (FRD §14.3)

The Group B side is around **Week 6–7** (alert queue, lifecycle, case creation).
The Group A side is around **Week 3–4** (ingestion done; no entity resolution,
no risk scoring, no rules engine). **GATE 2** (Week 7 — "first end-to-end alert
appears in the queue from a real detection run") is already demonstrable.
**GATE 3** (Week 10 — full chain through to a *decision*) is not: maker-checker
and evidence are at zero.

---

## 4. Stack and layout

- **Backend**: FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, Python 3.11
- **Frontend**: React + TypeScript + Vite, TanStack Query, react-router
- **Database**: PostgreSQL 16
- **Auth**: JWT access token + rotating refresh token, argon2 hashing
- **Packaging**: Docker Compose
- **Testing**: pytest

```
backend/
  app/
    core/          security.py, rbac.py
    models/        15 SQLAlchemy models
    routers/       alerts, audit, auth, cases, detection, ingestion, overview, transactions
    schemas/       Pydantic request/response models
    ml/            feature_set.py, loader.py, features.py, build_features.py, reference.py (fs_v2)
    reference/     geo_list_v1.csv (the organisation's configured list)
    services/      ingestion.py, audit.py, detection/p02_structuring.py,
                   detection/active_rules.py
    scripts/       seed.py, run_detection.py, generate_bulk_transactions.py,
                   generate_raw_dataset.py, raw_contract.py, load_raw_dataset.py,
                   audit_scenario_artefacts.py
  alembic/versions/  0001 … 0006
  tests/             18 test modules, 347 passing
frontend/src/
  api/           client.ts (token refresh), alerts, cases, data, audit, auth
  pages/         Login, Overview, AlertQueue, AlertDetail, CaseDetail, ModelFlags, Audit
  components/    Layout, ProtectedRoute, StatusBadge, ModelSignals, Icon, Notices
docs/            FRD + TRD PDFs, screenshots/, PROJECT_CONTEXT.md
```

### Deployment deviation (needs ratification)

TRD §5.1 specifies **11 services**: nginx, web, api-detection, api-investigation,
api-iam, worker (RQ), scheduler, postgres, redis, minio, backup job.
`docker-compose.yml` has **3**: db, backend, frontend.

Consequences: without MinIO, FR-811/813 (content-addressed evidence storage)
cannot be built as designed; without worker/scheduler, detection runs are
permanently manual (FR-306). This is a reasonable solo-build decision but it is
**not yet recorded as an ADR**.

---

## 5. What is actually built

### Auth and RBAC (FR-1101, FR-1103 partial)
- argon2id password hashing; JWT access token, 15 min, **in memory only** — never `localStorage`
- Refresh token is an `HttpOnly; Secure; SameSite=Strict; Path=/auth` cookie named `fcip_refresh_token`, rotated on every use, backed by a server-side `sessions` table (hash only) so it can be revoked
- Idle timeout 30 min, absolute session 8h, lockout after 5 failed logins for 15 min
- `require_role(...)` FastAPI dependency per endpoint
- 4 of 9 roles exist: `ROLE_DATA_OPS`, `ROLE_ANALYST`, `ROLE_TRIAGE`, `ROLE_INVESTIGATOR`. Missing: `ROLE_ADMIN`, `ROLE_SENIOR_INVESTIGATOR`, `ROLE_MLRO`, `ROLE_AUDITOR`, `ROLE_MANAGEMENT`
- No central `authorize(principal, action, object)` function, no deny-by-default startup assertion

### Ingestion (FR-101, FR-102, FR-105)
- `POST /ingestion/transactions` (ROLE_DATA_OPS) registers an **ingestion batch** first: `BAT-000001` from a sequence, SHA-256 checksum, `source_system`, `business_date`, optional `expected_records`
- The same file cannot be registered twice for the same **(source system, business date)** → `409`. Same file on a different business date is allowed — that is a genuine re-send, and its rows quarantine individually as "already exists"
- Batch status: `REGISTERED` → `COMPLETED` / `NEEDS_REVIEW` (reconciliation mismatch, TRD C-02) / `FAILED` (structural failure, zero rows loaded, TRD C-01)
- The batch row is committed **before** parsing, so a structurally failed batch stays visible as `FAILED`
- `processing_log` records each stage in order, with an identity `seq` column because Postgres `now()` is transaction-start time and would otherwise make ordering arbitrary
- Valid rows → `transaction`; invalid rows → `quarantine_item` with original values and reason. Never silently dropped
- `GET /ingestion/batches`, `GET /ingestion/batches/{id}` (with full processing log)

### Detection: P02 Structuring (FR-307, FR-308)
Logic in `backend/app/services/detection/p02_structuring.py`. Parameters are
**data** since 29 Sep: the ACTIVE version of rule `RUL-0001`, seeded by
migration 0006 from the former `P02Parameters` constants (v1 holds exactly
these values). Every alert references its rule version. The seed was written
straight as ACTIVE, **bypassing maker-checker** until FR-304 and `ROLE_MLRO`
exist; the version's `change_summary` and an audit event
(`RULE_SEEDED_ACTIVE`) say so.

| Parameter | Value |
|---|---|
| `REPORTING_THRESHOLD` | IDR 500,000,000 |
| `BAND_LOWER` | 70% → IDR 350,000,000 (inclusive) |
| `MIN_COUNT` | 3 in-band transactions |
| `AGGREGATE_MULTIPLE` | 1.0× → window total ≥ IDR 500,000,000 |
| Window | 7 days rolling, non-overlapping, end exclusive |

Aggregated per entity across **all** accounts and channels, both directions.
IDR only (no FX conversion). Each alert stores the FRD §8.2 factors in
`detection_details` plus exact `window_start`/`window_end` and the applied
parameters, for FR-307 reproducibility. Re-running is idempotent.

### Alerts and cases (FR-601, FR-602, FR-604, FR-605, FR-608, FR-801)
- `GET /alerts?status=`, `GET /alerts/{id}`, `POST /alerts/{id}/disposition` (ROLE_TRIAGE)
- Disposition reason is mandatory, minimum 20 characters after trimming, else `422`. Only `OPEN` alerts can be dispositioned; a second attempt is `409`
- `POST /cases` (ROLE_TRIAGE, ROLE_INVESTIGATOR) — alert must be `ESCALATED` and unlinked. Case numbers `CASE-000001` from a sequence
- Alert states: only `OPEN` / `DISPOSED` / `ESCALATED` (TRD §17.2 specifies 10). Case states: only `OPEN` / `IN_PROGRESS` / `CLOSED` (spec has 7), and only `OPEN` is reachable

### Audit (FR-1104, FR-1105)
Every material action writes `audit_log` **inside the same transaction** as the
change, so a failed audit write rolls the change back (TRD ADR-004).

| `object_type` | Transitions |
|---|---|
| `BATCH` | `NULL→REGISTERED`, `REGISTERED→COMPLETED\|NEEDS_REVIEW\|FAILED` |
| `DETECTION_RUN` | `NULL→COMPLETED` on every run — "ran and found nothing" stays distinguishable from "never ran" |
| `ALERT` | `NULL→OPEN`, `OPEN→DISPOSED\|ESCALATED` |
| `CASE` | `NULL→OPEN` |
| `AUDIT_EXPORT` | `NULL→EXPORTED`, recording the filters used |

`GET /audit` filters by `correlation_id`, `object_type`, `object_id`,
`actor_email`, `date_from`, `date_to`. Ordered oldest-first, so a
`correlation_id` search reads as the chain in order (NFR-13).
`GET /audit/export` returns CSV and is itself audited (FRD §4.1.10).

### Synthetic raw dataset (DEP-01 — TRD §6.1, §11)
`app/scripts/generate_raw_dataset.py` generates the **full banking source
schema**: 8 CSVs + manifest, not the narrow CSV the skeleton ingests.

Files: `customers.csv` (20 cols), `business_customers.csv` (16), `beneficial_owners.csv`,
`accounts.csv`, `merchants.csv` (MCC, expected bands), `devices.csv`,
`transactions.csv` (16 cols), `watchlist.csv`, plus `manifest.json`
(per-file SHA-256, `synthetic_declaration: true`), `labels.csv`,
`label_transactions.csv` (per-row ground truth, since 1.2.0),
`data_dictionary.md`, `scenario_catalogue.md`, `generation_report.json`, `seeds.json`.

Profiles: `tiny` 1% (CI), `small` 5% (default), `full` 100% (~421k transactions in 6s,
TRD §11.1 target 420k). All volumes land inside TRD §11.1 targets. Generator version
**1.4.0** (TRD §11.7: bumped whenever the same seed would produce different bytes).

**1.2.0 (30 Sep) removed the scenario artefacts** (§8): an automatic audit
(`audit_scenario_artefacts.py`) compares every raw column between scenario and
background rows. It also added the **ATO** scenario (60 + 30 look-alikes at
full), ordinary phone changes, a device of its own for every party with ~120
shared (TRD §11.1), and `label_transactions.csv`. **1.3.0 (30 Sep)** gave every
party the counterparties TRD §11.2 describes (a small stable set for retail, a
broad payer base for business) instead of a random one per row: a first-time
counterparty is 25% of individual and 30% of business payments, 100% of ATO's.
**1.4.0 (30 Sep)** makes the population behave as TRD §11.2 describes it, every
statement measured before and after (table in §8): heavy-tailed activity within
the same total, coherent top-ups and bills, weekly merchant settlement, tickets
consistent with the MCC, look-alikes that resemble their pattern, and boundary
cases on each pattern's own threshold. It is the last generator change before
training. Audit: 1.1.0 has 37–38 flags, 1.3.0 and 1.4.0 have 0 on five seeds
(the audit now also stratifies by entity activity and judges the
counterparty-new view within transaction type and one-sided, see README). ML
datasets: training = full, seed 20260923 (421,282 transactions, 754 positive
entities); test = full, seed 20261001 (421,456, 754); not committed, commands in
the README.

**Custom scale:** `--target-transactions N` (min 20,000) derives every volume
from N by the full profile's ratio, calibrates the row count to exactly N using
unlabelled parties only, and floors each pattern at 5 scenarios, recording all
three in the report's `scale` block. At 100,000: 1.4 s, exactly 100,000 rows,
only the 12 boundary cases floored (1 → 5). Presets are byte-for-byte unaffected.

Key properties:
- **Deterministic** — same seed reproduces every file byte-for-byte (T-GEN-01)
- **Provably synthetic but structurally correct** — NIK-shaped IDs encoding gender the real way (female birth day +40), on province prefix `99` which is never issued; `+62899` phone block; RFC 5737 IP ranges
- **Population mix held exactly** (TRD §11.2) — retail 62 / business 18 / control 8 / edge 8 / injected 4, as exact counts at every scale; individual sole traders fill the business cohort beyond the ~11% that §11.1's real businesses supply
- **Labelled** — all 12 patterns and ATO get injected positives and behavioural look-alikes (8 patterns also boundary cases on their own threshold), each writing to `labels.csv`, and every row they emit to `label_transactions.csv`. Each entity carries at most one label, and the control cohort is never touched
- **Deliberately defective** — 12 defect types at controlled rates (TRD §11.4)
- **ER population** — 5 constructions per TRD §11.5, each stating what resolution must do

Measured on the shared `Small` (1.4.0) through the real API: 20,916 rows read,
20,458 accepted, 458 quarantined across every defect type. P02 raises exactly
2 alerts: **2/2** injected positives, **0/2** labelled look-alikes, **nothing**
on the 42-entity control cohort (FRD §8.14). On `full` (1.4.0), checked offline
on both ML seeds: 45/45 positives, 0/30 look-alikes, 0/830 control, plus 14/18
cross-pattern hits on entities labelled P07/P08, whose values fall inside P02's
band, and no unlabelled hit.

### ML feature library, fs_v2 (stage 1b and fs_v2, 30 Sep)
`backend/app/ml/`: `feature_set.py` (registry, locked parameters with their
source, rendered to `docs/ml/feature_set_fs_v2.md`), `loader.py`, `features.py`,
`build_features.py`, `reference.py`. **fs_v2** differs from fs_v1 in one
feature: P10's ticket is divided by its MCC's reference ticket
(`TICKET_MULTIPLE_R30D`, FRD §8.10's factor name), the training data's median
per MCC (AS-04), instead of the declared band's midpoint. On the training seed
it removes every ordinary business-week over 3x (5.9% under fs_v1) and every
background P10 fire (9), with P10 positives and look-alikes unchanged. Two units: **AML** one row per (entity, calendar week the
entity transacted), **Fraud** one row per transaction, as of that transaction.
`aml_features(history, as_of, context)` and `fraud_features(history, i,
context)` work for a single entity, which is what live monitoring will call.

- **No leakage, tested**: the loader reads only allow-listed files and
  columns; deleting every ground-truth file, smuggling a scenario column into
  the transactions, or renaming every identifier leaves every feature value
  unchanged; no feature reads the future (and the test is shown to catch a
  feature that does)
- **Parity**: the loader applies ingestion's own validation, so the features
  describe exactly the rows the upload endpoint stores (20,458 on Small, tested
  against the real ingestion service); one entity built alone gets exactly its
  batch features
- **Short history is explicit**: a feature comparing with the entity's own past
  is NaN below the FRD threshold that owns it (P01 20 transactions, P04 30
  days, P07 6 weeks, FR-401 30 transactions over 30 days); novelty features
  (new device, counterparty, merchant) are NaN under 30 days of history
  (`min_history_days`)
- Full training profile (1.4.0): 149,115 AML rows and 412,015 Fraud rows in ~43 s
  (1.3.0: 197,903 and 396,788; fewer entity-weeks because quiet entities now
  skip most weeks)

### ML training (stage 2, 30 Sep)
`app/ml/labels.py` (the only reader of the ground truth), `models.py`,
`comparators.py`, `train.py`. Two LightGBM models on the training seed, AML
(per entity-week, owns P01–P03, P06–P11) and Fraud (per transaction, owns ATO,
P04, P05); artefacts in `backend/ml_models/` (ignored), each with a
`model_card.json` carrying the TRD §10.5 envelope (`ANOMALY_MODEL`, state
`DRAFT`: the model takes C-07's place, supervised by directive). Validation =
20% of training entities, by scenario, stratified; thresholds: max F1 flagging
no control-clean unit. Validation (not the test set):

| | AML AP / P / R | Fraud AP / P / R |
|---|---|---|
| LightGBM | 0.998 / 0.992 / 0.981 | 0.997 / 0.991 / 0.991 |
| Logistic regression | 0.990 / 0.965 / 0.954 | 0.960 / 0.893 / 0.927 |
| FRD default rules (offline) | 0.436 / 0.470 / 0.927 | 0.558 / 0.800 / 0.694 |
| TRD §10.2 anomaly score (AS-05) | 0.039 / 0.200 / 0.065 | 0.139 / 0.806 / 0.176 |

No scorer flags a control-clean entity. Canary (ten shuffles): mean ROC-AUC
0.41 (AML) and 0.43 (Fraud), every shuffle below the real model. Near-perfect
validation on synthetic data is the warning the plan anticipated; stage 3's
leave-one-pattern-out and ablation answer it.

**Training and test volume verified 7 Oct from local artefacts.** Both use
generator 1.4.0, Full profile; all figures below describe synthetic data.

| Dataset | Generator seed | Raw transactions | Accepted transactions | AML feature rows | Fraud feature rows |
|---|---|---|---|---|---|
| Training | 20260923 | 421,282 | 412,015 | 149,115 | 412,015 |
| Separate test holdout | 20261001 | 421,456 | 412,160 | 149,150 | 412,160 |

After the documented label-group exclusions, the AML model fit uses 113,340
entity-week units, with 27,920 units for internal validation; the Fraud model
fit uses 314,013 transactions, with 76,309 for internal validation. This
validation split belongs to the training seed; the separate test seed is not
used to choose thresholds. Sources: each dataset's `manifest.json` and
`features_fs_v2/build.json` under `backend/ml_data/`; each model's
`model_card.json` under `backend/ml_models/`; `docs/ml/evaluation_v1.md`
(test provenance and the AML/Fraud evaluation sections). CSV record counts and
SHA-256 checksums were checked against the manifests, whose hashes match the
build reports and model/evaluation artefacts.

Both raw datasets were generated on **30 September 2026 before model fit**;
the test holdout was evaluated in stage 3 after training. `20261001` is a
generator seed, not the date the test dataset was generated. The volume
exceeds 100,000 source transactions, but AML fit rows represent entity-weeks.
Testing another output of the same synthetic generator does not establish
performance on real transactions. Stage-3 label recall (AML 529/529; Fraud
153/155) also differs from unit recall (98.4% and 99.3%, respectively).

### ML in the app (stage 4, 6 Oct)
The models run inside the app. `POST /detection/run` (Overview's button, also
`app.scripts.run_detection`) runs every ACTIVE rule, then every ACTIVE model
version; `GET /ml/models` and `GET /ml/scores` read them; alerts carry a
`model_score` and, in their detail, `model_signals`. New: migration 0007 (the
transaction contract gains type, counterparty country, merchant, device, source
status; `merchant` and `device` master tables), migration 0008 (`model_version`
with the TRD §10.5 envelope, immutable; `ml_score`, insert-only; the `ML_SCORE`
rule RUL-0002 seeded **DRAFT**), `app/services/ml_scoring.py`,
`app/scripts/register_models.py`, a *Model flags* page. Decisions taken by
Jevon (6 Oct): build CF-05 (a) and (b) with `ML_SCORE` DRAFT until the
mentor's written confirmation; test on the full test seed loaded by script.

- **Parity by construction**: a run rebuilds the feature library's `Dataset`
  from the database and calls the training code (`build_matrices`, the stored
  MCC reference), so scores equal the offline ones. Tested on Small; at full
  size the app flagged exactly the units the models flag offline (1,975 AML
  entity-weeks, 4,339 transactions)
- **Integrity**: a model version is checked against its definition hash and
  against the feature set and MCC reference it was trained on, whenever it is
  loaded; the database refuses edits to a version and to a stored score
- **Stored**: units at or above threshold, plus every week of an entity with a
  rule alert (the alert's supporting signal), each with its eight strongest
  named features (BR-401.3); FR-406's notice and the synthetic notice on every
  surface
- Measured at full size: 412,160 rows ingested by `--ingest` (exactly the
  offline loader's), one detection run in 44 s and ~2.4 GB, 65 P02 alerts,
  each with a model score of 0.94 or more; no alert from a score (DRAFT)
- Still a bypass: models are registered ACTIVE without maker-checker (FR-405's
  flow and ROLE_MLRO do not exist), like RUL-0001

`app/scripts/load_raw_dataset.py` bridges it into the skeleton and **prints
which columns it could not carry across** (merchant, device, IP, source status,
business date, transaction type) — that gap is the distance to the full pipeline.
It checks the manifest first (TRD §6.1): refused unless declared synthetic
(FR-501) and every file matches its SHA-256.

**Historical shared datasets (withdrawn 15 October):** `Tiny`, `Small` and
the old generated ML/demo corpora have been removed under Jevon's explicit
replacement instruction. Generator 1.4.0 source and old model evidence remain
for regression/history; tests generate their own temporary fixtures. They are
not training data for `behavioral_v1`. The old freeze/regenerate rule does not
override the authorised replacement. Use §14 for the current data path.

### Frontend
`/login`, `/` (Overview: tiles, transaction table with search/filter/paging,
quarantine list, ingestion batch list, upload + run-detection controls),
`/alerts`, `/alerts/:id`, `/cases/:id`, `/audit`.

Role-aware: the disposition form renders only for ROLE_TRIAGE on `OPEN` alerts;
"Open case" only for ROLE_TRIAGE/ROLE_INVESTIGATOR on `ESCALATED` alerts. The
backend enforces the same rules — the UI just doesn't offer what would be
rejected. Correlation IDs on alert and case detail deep-link into the audit
trail, which makes UAT-12 one click.

---

## 6. NFRs proven by measurement

| NFR | Requirement | Status |
|---|---|---|
| NFR-05 | Ingest 100,000 records within 10 minutes including validation | **4.4 seconds** end-to-end through the real endpoint — ~130× inside budget. Upload cap was raised 10 MB → 50 MB because a realistic 100k file is ~10.5 MB |
| NFR-14 | Every alert explainable from alert detail alone | Satisfied for P02 |
| NFR-15 | No real personal data, lists or credentials anywhere | Satisfied |

The other 15 are untested.

---

## 7. Known simplifications (deliberate, all documented in README)

1. **`customer_id` stands in for `entity_id`.** FRD §8.2 aggregates per *entity*; entity resolution isn't built. Each customer is its own entity. One grouping key to swap later
2. **Rules are code, not data.** TRD §9 / ADR-006 require versioned SQL templates with an immutable `rule_version` table. P02 is hardcoded Python
3. **No scheduler.** Detection is triggered manually
4. **No CSRF token on `/auth/*`.** `SameSite=Strict` already blocks cross-site carriage of the refresh cookie
5. **No frontend tests in the repo**
6. **CSV ingestion covers transactions only.** Customers and accounts are seeded reference data
7. **Naive timestamps read as UTC**
8. **Batch and alert are separate audit chains.** UAT-12 asks for one correlation ID from batch to report, but an alert's evidence window can span several batches, so a single chain isn't well defined. Linked via `transaction.ingestion_batch_id`. **Needs a decision**
9. **All roles can read the audit trail** because `ROLE_AUDITOR` doesn't exist yet

---

## 8. Open questions — the most important section

### FRD §1.7 — MQ-01 to MQ-10, all still unanswered

These were due **Week 3** (DEP-11). The FRD cannot be frozen to v1.0 without
them, and the TRD sits under FRD v1.0. Each has a proposed default in the
document; several are **already implemented as their default without mentor
ratification**.

| ID | Question | Proposed default | Status in code |
|---|---|---|---|
| MQ-01 | Large-transaction thresholds: IDR 100M individual / 500M merchant? | adopt, make configurable | not built |
| MQ-02 | Structuring: fixed reporting threshold or pure behavioural clustering? | fixed threshold + behavioural band | **implemented as the default** |
| MQ-03 | Customer/merchant-facing views in scope? | out of scope | not built |
| MQ-04 | Two-eyes or four-eyes for `DRAFT_REPORT_RECOMMENDED`? | two-eyes, MLRO mandatory checker | not built |
| MQ-05 | Is AI narrative required or stretch? | required but degradable to template | not built |
| MQ-06 | Native graph database or relational projection? | relational first | not built |
| MQ-07 | Audit retention posture? | keep for project, document 5-year production stance | partial |
| MQ-08 | Specific Indonesian report template (LTKM-like) or generic? | generic fictional, clearly labelled | not built |
| MQ-09 | Is automatic alert closure ever allowed? | exact-duplicate suppression only, fully audited | **affects FR-310 design** |
| MQ-10 | A↔B integration: in-process calls or internal HTTP API? | internal HTTP with versioned contract | monolith built instead |

**MQ-02 is the most urgent.** If the mentor picks the other option, the P02
detector is redesigned.

### Our own assumptions — not from the FRD/TRD, awaiting ratification

Where the spec is silent, the build still had to pick something. These are
**our choices, not spec values**, tracked here the same way as MQ-01…MQ-10
until the mentor ratifies or replaces them. The `AS-` IDs are ours, not the
FRD's.

| ID | Where the spec is silent | Our assumption | Status in code |
|---|---|---|---|
| AS-01 | ~~Rule severity vocabulary~~ | **Retracted 29 Sep, not an assumption.** FRD §8.0 defines the scale: "Skala tingkat keparahan: CRITICAL, HIGH, MEDIUM, LOW". The first search looked for "severity"; the FRD says "tingkat keparahan" | the `rule_severity` enum matches FRD §8.0 exactly; a test pins it |
| AS-02 | The **floor on the standard deviation** in FR-401's z-score: TRD §10.2 writes `max(sd, floor)` without a value | one transaction (or counterparty) for count z-scores; 10% of the baseline mean for value z-scores | **implemented** in feature set fs_v1 (`z_sd_floor_*`) |
| AS-03 | **`LOW_CONFIDENCE_BASELINE` threshold** (FR-401 E2: "batas atas yang dikonfigurasi", no value) | none invented: `BASELINE_CV` is exposed as a feature and the model uses it; the label threshold stays **open** | not a threshold in code |
| AS-05 | **Weights and clipping of the TRD §10.2 anomaly composite** ("kombinasi berbobot terdokumentasi dari kontribusi per feature yang dipotong", no values) | equal weights over the five baseline deviations fs_v2 has (z of count, value and distinct counterparties; JSD of channel mix and hour profile), \|z\| clipped at 5 and scaled to [0, 1]; no baseline, no score. Used only as the unsupervised comparator | **implemented** in `app/ml/comparators.py` |
| AS-04 | **The category band in P10's ticket test** (FRD §8.10: "3× titik tengah pita kategori", no bands given) | the **median incoming ticket per MCC over the training dataset** (a peer-group baseline), stored as the versioned artefact `mcc_ticket_ref_v1` and used as it is at test, inference and live time, never recomputed from the data being scored. Not taken from the generator's configuration, which would let the feature read the recipe. Decided by Jevon, 30 Sep | **implemented** in feature set fs_v2 (`TICKET_MULTIPLE_R30D`, `app/reference/mcc_ticket_ref_v1.json`, `app/ml/reference.py`) |

**AS-06 — reversible UI presentation choice (7 Oct):** Jevon's request
"make over ui nya" is implemented as a redesign of the existing production
pages, with a light workspace, sidebar and responsive tables. Alert and
transaction pages show 25 rows; model scores and audit show 50. These are
client presentation choices, **not FRD/TRD values or model parameters**.
No new backend workflow or model-result assumption follows from this choice.

**AS-07 — source contract and incomplete identity/time (14–15 Oct):** USD is
Jevon's explicit confirmation, not an inferred conversion. Unspecified source
timezone remains unknown; UTC is a storage carrier only, with date/minute
precision retained. Date-only transactions become available at day end for
historical features. Each source account gets one anonymous observation proxy;
the schema's technical `INDIVIDUAL` value does not identify a real person.
No counterparty network, MCC, country, owner identity or FX rate is invented.

**AS-08 — new synthetic stress design and estimator defaults (14–15 Oct):**
Within the authorised replacement/generation work, use source-conditioned
joint resampling, coherent simulated account profiles, neutral identifiers,
explicit simulated UTC timestamps and overlapping benign lookalikes. Recipes,
250 target rows/account, 12% stress/24% lookalike account shares, 180-day
generated windows, seeds, perturbations and dormancy gaps are **experimental
design choices, not FRD/TRD values or observed crime prevalence**; manifests
record their exact parameters. The baseline Isolation Forest uses 100 trees,
256 subsamples and a fixed inclusive score threshold of 0.5, with no fitting
or threshold tuning on labels. The threshold is an isolation-score reference,
not a fraud probability or approved operating point. Poor evaluated quality
keeps these candidates DRAFT; these assumptions are not mentor ratification.

**AS-09 — authorised retraining experiments (16 Oct):** Jevon explicitly
approved all proposed source-only/mixed comparisons, validation-directed
data/feature repairs and a new final simulation after freezing. Keep the
existing generator and datasets immutable. Research alternatives may use a
minimum-30-prior-observation reference (all oldest-boundary availability ties
included), instead of requiring 30 observations inside 90 days; this is named
separately and does not replace the FR-401 baseline. Preserve the 30-observation/
30-observed-day gate, calendar-time exposure and missing-value semantics.
Date-only history never acquires intraday ordering from identifiers. Relative
gaps describe availability bounds, not recovered physical inactivity.

The experiment declares source-only, mixed and equal-origin fit sampling,
100 trees, subsamples 256/2048, fixed 0.5 or training-score quantiles
0.95/0.97/0.99/0.995, and per-unit selection by validation F1, then AP, lower
unlabelled-source review load and identifier. Eligibility retains at least
80% of the mixed-reference total and small-amount true positives and does not
increase source review load. The common small-amount cutoff is source-training
q25. These are **research design choices, not approved operating thresholds**;
80% permits a 20% coverage loss, which must be shown. Balanced sampling occurs
after full histories are built. Labels never enter fitting/preprocessing, but
synthetic validation labels do inform candidate/threshold selection. A new
200,000-row simulation follows frozen hashes; known source parents/recipes
limit independence. All results stay offline DRAFT and do not change CF-05,
the application registry, P02, permissions or current demo data.

**AS-10 — authorised robustness repair and separate AML benchmark (16 Oct):**
Jevon approved all five proposed follow-up steps after the first retraining.
A NEW generator retains source-parent calendar spans, source-style day/minute
precision and unknown timezone, adds a label-independent ordinary hiatus and
matched legitimate dormant-reactivation controls, and retains ordinary
prehistory/follow-up around interventions. The prior generator, data and models
stay immutable. Account-disjoint partitions overlap in calendar support;
they are explicitly **not chronological holdouts**. Extra clones do not add
independent customers. The 12%/24% simulated account allocations, 20% shared
hiatus mechanism and other manifest values are declared experiment choices,
not observed crime rates or FRD/TRD thresholds.

New research selection must retain **100% of reference true positives** overall,
on low amounts, in each of three source-parent validation groups, on low amounts
within those groups, and per stress recipe (plus clock slices when available).
All descendants of a source parent share a group; these are heldout groups,
not three model refits. Synthetic false positives and unlabelled-source flags
must not increase. Rank by precision, AP, source workload and identifier;
the reference is the fallback if no improvement passes. Three fixed feature/
subsample configurations and TRAIN-score quantiles .90/.95/.97/.99 are research
choices. Labels inform audit, feature design and validation selection, but
never estimator fitting or preprocessing. Final data is a new stochastic draw
after freeze, not independent real-crime evidence.

An external sender–receiver simulator benchmark is a separate research arm;
its published labels describe simulator SARs, not proven laundering. Report
licence/provenance, account/time exclusions and pattern retention. Its graph
is never merged into the Kaggle observations. This authorisation does not
approve deployment, model registration, changes to P02 or CF-05 activation.

**AS-11 — approved precision experiments and review readiness (20 Oct):**
Jevon approved the proposed benchmark repair, distinguishing evidence, peer
comparisons and recall-constrained threshold selection. Keep the observationally
equivalent generator controls and historical evidence unchanged; extra dummy
copies cannot reveal missing intent. Use the full published AMLSim network in
12/6/6 chronological 30-day windows with known-account scope, not account-edge
removal. Compare graph IF256/2048 and a TRAIN-only activity-quartile peer view;
disclose absent low-amount SAR positives and complete-pattern versus fragment
denominators. Complete hits are any endpoint flag at window end.

For an independent FRAUD arm, use OpenML 1597 v1's explicit numeric adapter,
opaque V1–V28 and Amount. Currency remains unknown source units; the prior USD
confirmation belongs to the original bank dataset. Preserve whole Time ties
in 60/20/20 chronological row targets; exclude Time/Class/IDs from predictors.
Compare raw IF256/2048 and a TRAIN-only 16-cluster PCA peer view, without claiming
customer identity or upstream PCA isolation. Six forests use 100 trees and
fixed 0.5/TRAIN q90/q95/q99 options. These numbers, peer floors and grouping
choices are research parameters, not FRD operating points or mentor approval.
Validation labels can select after all unsupervised fits; no final retuning.
The original final FP-cap omission and FRAUD integrity reproduction are
disclosed in §17, with unchanged selection/scores verified rather than
misrepresenting a new independent final.

Create a 300-case stratified blinded review packet (150 per unit), including
flagged/nonflagged and low/other-amount observations from source validation.
Keep actual human judgements PENDING until supplied; observed NORMAL/ANOMALOUS
is not confirmed legitimacy/crime. Missing/insufficient review remains unresolved,
not a zero label. Sampling-weighted anomaly agreement is distinct from fraud
precision. An offline HTML view and immutable CSV import do not modify live
alert dispositions. Review blinding is logical file separation, not encryption.
All source licensing/clock/identity limitations persist; no promotion or CF-05
change follows from this approval.

**AS-12 — model lab file limits (27 Oct):** a lab dataset holds at most
500,000 rows (the upper end of the capstone brief's synthetic volume), because
training and monitoring run inside the request until a job runner exists. CSV
and Parquet share the existing 50 MB upload cap. A Parquet file is read into the
same text cells a CSV would hold (`app/services/tabular.py`: positional numbers,
exact decimals, ISO timestamps with an offset only when the file stores one,
dates as dates), so every existing validator and quarantine reason applies
unchanged. Mentor request, 27 Oct.

**AS-13 — monitoring uploads in a lab dataset's layout (27 Oct):** a new file is
mapped with the dataset's saved mapping; a label or category column in it is
ignored. It is ingested as an FR-101 batch (source system `MODEL_LAB`,
expected records = rows in the file); rows that fail validation are written as
mapped so ingestion quarantines them with a reason, and the batch accounts for
every row. Account numbers the platform has never seen get anonymous observation
proxies (`OBS-<number>`, `OBSERVATION_PROXY`), exactly as
`load_behavioral_dataset` builds them; existing accounts, proxy or real master
data, are used as they are. An account with two currencies stops the upload (no
FX). Detection then runs as `POST /detection/run` does: P02, then every ACTIVE
model.

**AS-14 — model approval (27 Oct, FR-405 "sama seperti FR-204"):** only an
Analyst submits a lab DRAFT (Data Ops may still train and save drafts); only an
MLRO approves, returns it to DRAFT, or suspends an ACTIVE one; the approver may
be neither its creator nor its submitter, and a refused self-approval is
recorded (FR-405 AC2). Justifications and notes need at least 20 characters, as
alert dispositions do. Approval retires the previously ACTIVE model of the same
unit (`superseded_by` set; `uq_model_version_one_active_per_unit` holds) and
applies from the next detection run. The lab's validation and test results
stand in for FR-405's simulation (`simulation_reference = lab_run:<id>`). No
schema change: migration 0008 already lets state and approval provenance move.

**AS-15 — model alerts switch (27 Oct, CF-05 (b)):** model alerts are the seeded
`ML_SCORE` rule (RUL-0002 v1) moved DRAFT → ACTIVE by an MLRO — with a model
approval or from the lab's switch — never by default or by a migration, so
existing deployments and tests behave as before until an MLRO acts. The seeded
rule has no maker submission; this is the same documented bypass as RUL-0001.
Grouping, reason text and evidence are `raise_ml_alerts` unchanged (one alert
per account and source-clock day for transaction models); a threshold below 0.01
is now printed with two significant digits instead of `0.00`.

**AS-16 — current Lab quality measurement (4 Nov):** Jevon asked to test the
current system after the collaborative changes. Preserve native Lab mapping,
all eight groups, 60/20/20 row split, model seed 20261026 and three algorithms.
Use unchanged generator 1.4.0/sample policy on a new 100k source (seed 2026110401,
reference 2026-09-30, minimum 25), then freeze validation-AP selection/native max-F1
thresholds before another 100k draw (seed 2026110402, reference 2027-03-31).
A validation-fixed amount-only cutoff is a diagnostic, never an extra Lab
winner. These are measurement settings, not FRD operating points. Keep the
existing exposed internal test as development evidence. Final features use
new-episode history and frozen TRAIN vocabulary; no training-file history is
joined by recurring identifier tokens. Hash inputs/code/model texts/contracts
at creation and check original expectations through final evaluation.

Use a temporary PostgreSQL 16 cluster for integration tests; no live app state
is changed. Report transaction-level pattern/small-amount denominators and
post-final findings honestly: ATO/P05 positives absent from TRAIN, P04 dominates
final labels, and accepted generated date defects overlap the exposed internal
test's calendar. Do not filter/retune after the final or call this real fraud,
AML quality, independent customers or an ACTIVE deployment-artifact test.

**AS-17 — authorised Lab evaluation repair (4 Nov):** Jevon's “gas” approves
the proposed evaluation, TRAIN-coverage, retraining and monitoring repairs;
the AML account-week Lab remains a separate later stage. First training locks
mapping, 50–80% TRAIN share and protocol by exact source-byte SHA; duplicates
share the protocol. Whole availability groups stay together, with conservative
day-end availability when time precision is absent. Feature/model experiments
use validation only until one run/model/threshold is locked before its final
TEST result. Exact repeat save is idempotent; other choices/refits after reveal
are refused. Re-encoded duplicates are not detected. Legacy exposed runs remain
unchanged and explicitly labelled, with comparison TEST metrics redacted. This
implements the mentor's validation-then-final direction and FR-405 versioned
provenance; it is not an automatic promotion policy.

**AS-18 — authorised separate coverage generator (4 Nov):** use new
`lab_behavioral_coverage_v1`, retaining the existing Lab upload schema and
unchanged enterprise generator 1.4.0, `raw_contract.py`, raw sources, Tiny/Small
and historical model/data artifacts. Fixed source 250,000 rows, seed 2026110403,
start 2024-01-01, 720 days; at least 100,000 actual TRAIN rows at share 0.6.
These design numbers are team assumptions, not FRD targets. Monthly ATO/P04/P05
positive and benign episodes cover TRAIN/VAL/TEST and low amounts; paired cases
share channels and history, with random identifiers. History has 32–64 observations;
P05 gap 100–120 days and 16–24 event transactions meet FRD §8.5's ≥90-day and
≥5-in-7-days branches even at low value. Amounts/currency are declared synthetic
IDR from the existing Lab schema, not conversion of the historical USD public
source. A 25% target of exact observable benign counterfactuals deliberately
limits perfect intent classification. Labels mean simulated interventions;
unlabelled public data is never relabelled as verified crime. Coverage checks
inspect source TEST label-support metadata, without source TEST predictions or
label-dependent repartitioning/retries. Chronological history/episode overlap
is disclosed, not represented as an independent-case holdout.

**AS-19 — fixed retraining measurement and monitoring alignment (4 Nov):** all
eight current groups, model seed 20261026, three native candidates. Native
highest validation AP chooses the winner; native validation max-F1 fixes default
thresholds, with no invented minimum recall target. Freeze original code/input/
mapping/model/selection hashes before final 100,000 rows, seed 2026110404,
start 2027-01-01 for 720 days, strictly after both new and old reference source
calendars. Evaluate all three fixed candidates plus validation-fixed amount-only
and the original pinned LightGBM on identical final rows; only native candidates
are eligible for the pre-final winner. Report per-pattern low-value row recall,
episode any-hit recall/delay, benign controls and matched old-model TP/FP guards;
do not select or retune after final. Preserve the original 0382821 source archive
and report/model hashes rather than declaring changed runtime code identical to
the prior audit. Temporary PostgreSQL 16.15 tests only. Monitoring uses the
approved model mapping snapshot and P01–P10 registry; only ACTIVE model versions'
stored flags create new ML alerts. No live migration, registration or activation
is authorised by this offline run. Jevon receives commit commands and pushes.

**AS-20 — user-supplied team labels and small offline learning study (10 Nov):**
Jevon supplied `transaksi_untuk_diflag.csv/.xlsx`, `kunci_jawaban.csv`,
`make_flag_dataset.py` and `PANDUAN_FLAGGING.md` from Downloads, then clarified
“dari kunci jawaban itu adalah flagging manual dari tim”. That direct instruction
supersedes the guide's original instruction not to train on the key. Record
manual provenance as user-reported; no reviewer identities/timestamps/agreement
history are supplied, and the accompanying script also writes a key in this
format. This cannot independently establish which labels were adjudicated.
Original inputs are preserved and hashed; the supplied generator is not run.

Exact one-to-one transaction_ref and matching account_number join615rows:
73positive/542negative, no missing/extra IDs or labels, no quarantine. Labels
mean team review decisions on synthetic records, not confirmed crime. Key
scenario/penjelasan and reviewer text never become features. Pattern metadata
only strips the trailing numeric episode suffix; DORMANT stays DORMANT, not
FRD P05 (there is no observed ≥90-day prior gap). The default60%TRAIN fails the
TRAIN→VAL category guard; Jevon explicitly selects70/15/15 (430/92/93 rows)
before any fit or prediction. Models and thresholds use native validation
selection; seal source/code/preprocessing/model/choice hashes before scoring
only the selected model's TEST. Allthree native algorithms/eight feature groups,
unchanged seed20261026. Keep the source TEST class-support inspection disclosed;
this is a small exposed development dataset, not a new blind final benchmark.

Limitations: only12 validation and15 TEST positives; TEST has STRUCTURING and
VELOCITY positives, without ATO/MULE/DORMANT. VELOCITY-2 crosses TRAIN/VAL;
episode independence is not claimed.613/615rows lack the minimum history gate;
source channel choices contain strong label shortcuts. No duplication/upsampling
to manufacture100k records, no old benchmark/model overwrite, DB access, model
registration/activation or promotion. The user authorises offline learning
only. These research choices are not FRD acceptance targets.

**AS-21 — authorised frontend visual refresh (12 Nov):** Jevon requests the
`ui-ux-pro-max` skill, analysis of the existing frontend, and a design plan
before implementation. The plan is explained first. Adopt navy navigation,
teal actions, a light canvas, semantic CSS tokens, system fonts, the existing
SVG family and a 4/8 px spacing rhythm across all eight existing page types.
Type sizes, colour values, radii, 44 px main controls and responsive breakpoints
are reversible UI design choices, not FRD/TRD numeric requirements. Keep all
API clients, handlers, validation, authentication, permissions, routes, model
policy/results, database, generator and shared data unchanged. Captions remain
visible (FR-406 / BR-406.1, TRD §10.6, FRD L-01; prior PDF verification in §13).
The design system is in `design-system/fcip/MASTER.md`. Browser QA uses an
isolated Chrome profile with all API calls fulfilled by fixtures; screenshot
counts/model metrics are invented QA examples, never new product results.

**AS-22 — authorised UI simplification (13 Nov):** Jevon requests a clean
interface without ornaments or unnecessary explanation, using `ui-ux-pro-max`.
Supersedes AS-21's navy sidebar and promotional split login with light,
single-line navigation, flat panels and a centred login form. Remove repeated
introductions, slogans and decorative icon blocks across the eight page types;
keep operational help, score units, errors, evaluation locks and approval
consequences. Optional upload metadata uses a native disclosure that preserves
entered values. The full synthetic caption moves to the shared footer; the
unchanged bilingual signal caption remains by the results (FR-406 / BR-406.1,
TRD §10.6, FRD L-01, PDF verification already recorded in §13). These are
reversible presentation choices; 224 px navigation, 360 px login, type sizes,
colours and radii are design choices, not FRD/TRD numeric requirements. No API,
auth, permissions, model, generator or data changes. The updated design reference
is `design-system/fcip/MASTER.md`. Fixture browser QA is recorded in PROGRESS;
its counts and metrics are invented UI examples, not new application results.

**AS-23 — local development port collision repair (13 Nov):** Jevon sees
Laravel's Vite landing page when opening FCIP. Read-only checks find the
separate `Documents/webapp` project listening on `[::1]:5173` (Vite) and
`127.0.0.1:8000` (PHP), overlapping FCIP's Docker host ports. Keep that project
running and use a gitignored `docker-compose.override.yml` on this machine:
FCIP web `http://localhost:5176`, API `http://localhost:8001`, each bound only
to loopback. Override the browser API URL and the exact CORS origin together;
retain the same localhost hostname and existing cookie security settings.
Port numbers are reversible local choices, not FRD/TRD requirements or team
defaults. An optional `docker-compose.override.example.yml` documents this
setup; the base Compose file and `.env` are unchanged. Only the backend/frontend
containers are recreated; the existing database container and volume are kept.
No seed, upload, detection, training or model-state action is performed.

**AS-24 — restrained visual refinement (13 Nov):** Jevon explicitly asks for
a more attractive UI without a flashy appearance, again using `ui-ux-pro-max`.
Retain AS-22's compact copy and optional batch disclosure, refining all eight
page types with a warm neutral canvas, forest green accents, dark selected
navigation, subtle panel shadows and stronger type hierarchy. Emphasise the
transaction-count card using colour only; do not invent trends or change any
metric, model status or API value. Reuse the shield SVG family and add compact
user initials; give login a centred white card on desktop and an unboxed form
on phones. Navigation width 240 px, body/support 15/14 px, 12 px panel corners,
38 px desktop metrics and 440 px outer login card are reversible design
choices, not FRD/TRD numeric requirements. Preserve the full demonstration and
signal captions (FR-406 / BR-406.1, TRD §10.6, FRD L-01, prior PDF verification
in §13), routes, handlers, validation, permissions, model policy and data. No
new dependency, external font, training, generator or local-port change.
Fixture QA evidence and limitations are in PROGRESS and the updated design
reference is `design-system/fcip/MASTER.md`.

**AS-25 — ML label/inference safeguards and development-data diagnostics (17 Nov):**
Jevon authorises readiness fixes, especially transaction flags. Explicit negative
label values and narrow exact-binary compatibility prevent unknown nonblank
answers from silently becoming normal. Pending/unresolved statuses cannot be
negatives; deliberately selected REVIEW positives may represent review-worthy
targets. These are implementation safeguards under FR-102/TRD §10.6, not a new
fraud definition. Keep legacy mapping JSON and saved prediction arithmetic;
reject nonfinite/misaligned scores, invalid model parameters/thresholds and
incomplete explanations before that model's inserts (FR-308/405). No new score
cutoff, feature policy or calibration is invented. The additive CLI retains
unlabelled observations as history, discloses reference labels/channel/category
support only for TRAIN, records mapping/source provenance and refuses output
overwrite. Its review items are descriptive, not production acceptance gates.
The earlier approved 70/15/15 share is used only to audit the existing 615-row
development source; no new final predictions or tuning occur. Existing training
still excludes blank-target observations before feature construction; the audit
explicitly discloses its different population. No generator/shared data,
historical artifacts, live DB, model activation, label target, mentor decision
or product-backlog order is changed. See §23 for verification and remaining work.
The existing AS-15 ML day/week grouping also gains FR-308/310 evidence handling:
an OPEN case-unlinked alert absorbs new score/transaction references with audit
and a creation snapshot; reviewed/case-linked alerts remain unchanged and new
uncovered scores produce a related finding. Exact reruns add no score/transaction
duplicates. This does not complete the global FR-310 hash-key/concurrency design.

**AS-26 — authorised beginner-focused interface redesign (17 Nov):** Jevon
explicitly switches to a complete UI/UX redesign while ML inputs are pending,
using `ui-ux-pro-max`. Supersede AS-21–24 visual/short-copy choices with cobalt,
navy navigation, light surfaces, task-oriented Indonesian names, relevant help
and an always-available `/guide` glossary. Existing eight pages are redesigned;
the guide is a new frontend-only route. Details retain original codes, rule
description/reason and arithmetic without exposing them as the first explanation.
Deterministic presentation helpers translate stored factors, preserve unknowns
and show up to two validated stored ML contribution values before the cutoff;
matching source currency requires explicit provenance. No inferred intent,
authorisation, baseline or probability. Numeric display preserves close/tiny
scores; backend values stay unchanged. Forms remain mounted across task views;
roles, 20-character reasons, approval/evaluation guards and mandatory bilingual
captions remain. A valid alert-status deep link is now honoured. Known auth
messages are translated without changing authentication semantics. Colours,
spacing, font sizes, breakpoints and QA viewports are reversible design choices,
not FRD/TRD numeric targets. Verification uses pure helper tests and isolated
browser fixtures; all screenshot metrics/data are fictional QA examples. No
backend, generator/shared data, model/threshold/label, live DB or activation change.

**AS-27 — delegated ML development recommendations (20 Nov):** Jevon's numbered
response authorises researching items 4–6 and retaining existing dummy data.
Interpret `1` as the first offered target, suspicious and worth human review,
without relabelling old targets or claiming mentor ratification. Treat his
taxonomy as design input, not reviewed reference decisions. Recommend strict
prediction-time context/unknown handling, evidence-backed review provenance and
same-population precision/recall/false-positive comparisons. Keep 70/15/15 roles,
disclose exposed finals/episode overlap, and avoid invented bank pass marks,
review capacity or calibrated probabilities. New fields/review-category names
and comparison criteria are development recommendations only; existing scoring,
sealed experiments, shared data/generator and stage order remain unchanged.
The research and source-specific feasibility findings are in ML_READINESS.md;
foreign guidance supplies examples rather than Indonesian legal thresholds.

**AS-28 — authorised transaction-context implementation (20 Nov):** Jevon's
"oke gas" authorises implementing the preceding existing-data development plan.
Keep the eight original groups/defaults and add three opt-in groups with 11
observations. Use his proposed 5m/1h/4h/24h source-clock windows as research
parameters, not FRD thresholds or adopted IDR50,000 probe rules. Preserve
counterparty IDs, native nulls, account/currency boundaries, unknown day-only
windows and no ordering among equal-time peers. Refuse flow features based on
an unmapped default direction. Describe amount/flow relations as observations,
not criminal intent or exact fund tracing. Preserve base behavioral_v1 values;
seal transaction_context_v1 as a separate hashed vocabulary marker and hash the
new module in Lab protocols. Existing mappings/score arithmetic are not rebased.
The new DB-free comparison fixes four feature variants and three native
candidates before fitting, reuses 70/15/15 roles on the existing source and
reports validation only. Channel-frequency removal is an ablation, not proof
of removing all source shortcuts. No label/generator change or TEST scoring;
keep every result OFFLINE_DRAFT and retain warnings/source/code/artifact hashes.

**AS-29 — authorised palette/font-only V-TEKI alignment (1 Dec):** Jevon asks
for his supplied screenshot's palette/fonts and explicitly preserves the UI.
Use V-TEKI's verified navy #051c2c, white and neutral greys, with its #2251ff
accent for focus/information. Bodoni Moda headings and Inter body/controls are
self-hosted Latin variable WOFF2 with original SIL OFL texts and font-display
swap; keep monospace IDs. Derived neutrals/hover/navigation shades are reversible
presentation choices, not FRD numerical requirements. Darken muted text for
selected 4.5:1 contrast pairs; preserve semantic status colours. Recolour existing
panels/buttons/favicon/browser theme without adding imagery, routes or content.
Heading weight follows the reference; all font sizes/line heights and non-colour/
non-font declarations remain. Existing JSX/behaviour/spacing/grid/radii/responsive
rules are untouched. No new dependency, backend, data, ML, generator, activation
or security change. Local font assets replace runtime third-party font loading.

**AS-30 — authorised demo-only dataset and packaging (1 Dec):** Jevon explicitly
requests a dataset for the upcoming demonstration plus instructions and menu
explanation. This authorises new isolated synthetic demo outputs, not changing
the existing client/research sources. Invoke the unchanged coverage generator
twice at its 20,000-row minimum, seeds 2026120101/2026120102, start dates 2022-12-01/
2024-12-01. These are reversible demo/reproduction choices, not FRD counts or
bank prevalence. Preserve its ATO/P04/P05 simulated targets; no new fraud rubric,
channel threshold, generator edit or Tiny/Small change. The new packager is a
read-only conversion of those sources: byte-identical labelled learning data,
label-free later monitoring data, separate one-to-one presenter key, checksums,
and refusal to overwrite or treat the same draw as new monitoring. Follow the
earlier 70/15/15 guidance; use defaults plus urutan/arus, leaving tujuan unselected
because this source lacks counterparty IDs. Native validation AP/default F1
chooses the model/threshold before selected final disclosure and monitoring.
Rehearse approval/activation only in a private temporary DB, not the live app;
report wrong flags and missed positives honestly. New files demonstrate workflow
and do not replace the 615-row study or establish independent bank performance.
Keep raw CSV/ZIP under ignored ml_data; commit tooling, checks and instructions.

**AS-31 — supplied company logo (4 Dec):** Jevon requests adding the company
logo from `/Users/jevon/Downloads/Compro`. Use the supplied `Logo V-TEKI HD.png`
white-background artwork, byte-identical and self-hosted, in the sidebar and
both desktop/mobile login identity slots. Keep the FCIP product name. Choose an
80 × 60 px 4:3 contain box with a white background, preserving source proportions,
colours and whitespace; dimensions are reversible presentation choices, not
FRD/TRD numerical requirements. Do not use the Institute mark or recreate/recolour
the supplied image. This extends the earlier palette/font request only as now
explicitly authorised by Jevon; application workflows and ML remain unchanged.

**AS-32 — company handoff and deployment defaults (4 Dec):** Jevon requests
an Indonesian README for the company, instructions for all nine seeded demo
roles, an easier environment template and removal of the three assistant Markdown
files from the tracked tree. Retain local copies and ignore their root paths.
Use the existing Compose services with localhost bindings for the demo. The
server override skips the database port publication and runs the API without
reload, with static web assets built for the company's HTTPS API URL. The
company supplies its own web server and reverse proxy. Port choices are
existing defaults and deployment settings rather than FRD/TRD requirements.

**AS-33 — local build instructions for the company (4 Dec):** Jevon narrows the
README to local build and execution. Use the existing Docker Compose flow and
show the default password next to each of the nine demo emails. Document Vite
preview on the same frontend port so the configured API origin continues to
work. Retire the server-only Compose override that accompanied the earlier guide.

**AS-34 — ready-to-use local environment in the repository (4 Dec):** Jevon
asks to include the requested `.env` directly in the project. Track
`config/local/.env` with the public localhost demo values from `.env.example`, so
new users can copy it into place from their clone. The Git ignore exception
covers only that path. Existing private `.env` settings stay in the project
root and continue to drive the current database.

### TRD §1.5 — conflicts still open

- **CF-01** (tied to MQ-09): boundary between forbidden autonomous closure and permitted exact-duplicate suppression
- **CF-05 — answered 27 Oct 2026 (V-TEKI mentors, relayed by Michael): option (b).** A score at or above an approved model's threshold raises its own alert, so detection is not only rule-dependent: fixed thresholds can be learned and evaded by staying just under them. Built as an MLRO switch of the seeded `ML_SCORE` rule (RUL-0002), see AS-15 and §18. Reason code RC-ML-01 and severity MEDIUM are still the team's proposal; a written confirmation from the mentors is still advisable. History of the question:
  anomaly score must not raise an alert alone, but there is no anomaly rule among the twelve patterns. Proposed: anomaly stays a supporting signal. **The ML pipeline is built so both answers work** (see "Mentor directives" below): (a) the score is a supporting factor on rule alerts, or (b) a score above a threshold raises its own alert — as a rule with pattern `ML_SCORE`, seeded DRAFT, which matches FRD BR-401.2 ("unless an anomaly rule is explicitly configured and approved via §5.3"). Choosing (b) is a state change on that rule, not a code change. **Direction from the mentor (30 Sep), awaiting written confirmation:** option **(b)**. The mentor's instruction to "categorise real and anomalous transactions and alert the admin" is read as a score raising its own alert, through the `ML_SCORE` rule configured and approved via §5.3 (BR-401.2), seeded with the same documented maker-checker bypass as RUL-0001. Option (a) stays as the explanation on the alert detail (the score and its top contributing features)

### Mentor directives, 29 September — ML pipeline, Fraud and AML

Two directives changed the plan:

1. *"Dataset harus dalam bentuk enterprise, jadi butuh ribuan data. Data masuk
   model, lalu di-training. Kalau sudah, dites pakai dataset baru, lalu
   dikembangkan ke live monitoring."*
2. *"Scope Financial Crime ada 2 dan harus dikerjakan semua: Fraud dan AML.
   Use case boleh memilih, tapi project harus tetap ada Fraud dan AML."*

**Historical decision, superseded by Jevon's unsupervised directive on
14 October (see §14).**
The TRD's model is *unsupervised*: a per-entity 90-day baseline with
standardized deviations (FR-401, ADR-007, TRD §10.2), with the generator's
labels as evaluation ground truth only (TRD §10.6). Directive 1 asks for a
model trained on labels. Decision (29 Sep): build the supervised model, feed
it the FR-401 baseline deviations as features, and report an FR-401-style
unsupervised score next to it in every evaluation. If the unsupervised score
does nearly as well, that is a finding, not a failure. FRD §3.2 keeps it in
scope: "satu proses fit offline yang dapat direproduksi dengan artefak
berversi"; automated retraining and MLOps promotion stay out of scope.

**Domain map.** The FRD does not split the twelve patterns into AML and
Fraud; it only names one role for both ("AML/Fraud Analyst", FRD §4.1.3).
This map is ours, proposed by the team and corrected against each pattern's
FRD §8 logic. Every evaluation metric is reported separately per domain.

| Domain | Patterns | Why |
|---|---|---|
| AML | P01, P02, P06, P07, P08, P12 | threshold, structuring, round-amount, value-step, geography and watchlist typologies |
| Fraud | P04, P10, **ATO** (new) | velocity bursts, merchant misuse (P10 also has a transaction-laundering, i.e. AML, angle), account takeover |
| Overlap (mule networks) | P03, P05, P09, P11 | pass-through, dormant accounts receiving funds, shared devices, funnels |

Two moves from the team's first proposal, **confirmed 30 Sep**: **P03**
(funds in and out within 24 h is the defining mule behaviour) and **P05**
(generator 1.1.0 builds it as a dormant account receiving one large *credit*,
which is a sleeper/mule shape; the fraud side of dormancy is covered by ATO).

**Domain is for reporting; model ownership is separate.** The domain column
above decides how results are grouped in every report. Which model *detects*
a pattern depends on how fast the behaviour happens, not on its domain. Two
models (decided 30 Sep):

| Model | Unit | Owns | Why |
|---|---|---|---|
| Fraud model | one row per **transaction**, scored when it arrives | ATO, P04, **P05** | things that happen in a moment: a takeover, a velocity burst, a dormant account coming back to life |
| AML model | one row per **(entity, week)** | P01, P02, P03, P06, P07, P08, P09, P10, P11 | patterns that build up over days or weeks |

So P05 is reported under Overlap but detected by the Fraud model, and P10 is
reported under Fraud but detected by the AML model (a merchant's profile is a
30-day picture). P12 is watchlist screening, outside both models' reach
(excluded from training, recall still reported). Every report also shows each
model's recall on the patterns it does not own, so cross-coverage is visible.

**Datasets.** Training: the Full profile, seed `20260923`. Test: **also the
Full profile**, seed `20261001` (decided 30 Sep; the 100k size gave ~15 ATO
and 8–14 positives per pattern, too few to trust). Both regenerate in ~6 s and
are not committed.

**ATO (account takeover) is a project extension, not one of the FRD's twelve
patterns.** Dormancy, then a device never seen for that entity, then a burst of
outgoing transactions. It is the Fraud use case, scored **per transaction**.
Its label code and any reason code need ratification.

**Fraud detection stops at an alert (NG-01).** A fraud score or a fraud alert
never blocks, holds, reverses or declines a transaction; the platform has no
write path to any payment system. "Live" fraud monitoring means scoring a
transaction as it arrives and raising an alert for a human, nothing more.

**Open items from this work:**
- **RC-ML-01**: an alert raised by a model score (CF-05 option b) needs a
  reason code, and the FRD catalogue (one code per pattern, §8.1–8.12) has
  none for it. Proposed `RC-ML-01`. Needs ratification. Since 6 Oct it is the
  reason code of the seeded `ML_SCORE` rule (RUL-0002 v1, DRAFT), together with
  a severity of **MEDIUM**, also ours (FRD §8.0 gives severities per pattern;
  P04, P05, P07 and P09, the closest, are MEDIUM)
- **ATO label and reason code**: not in the FRD catalogue. Needs ratification
- **`geo_list_v1`** (`backend/app/reference/geo_list_v1.csv`) is the
  organisation's configured high-risk geography list, with the same standing
  as P02's threshold: configuration, not derived from the countries any
  scenario uses. The generator builds its P08 exposure against the same
  organisational list, as it builds P02 against the threshold
- **Labels for stage 2** (from building the features): a positive row is a
  week, or a transaction, that contains the labelled entity's own scenario
  rows (`label_transactions.csv`), not any week overlapping a label window
  (P05's window spans its whole dormancy). Entities that took part in a
  scenario without carrying its label (P11's senders) are excluded from both
  training negatives and false-positive counts, and reported as a group of
  their own
- **Stage 3 reports a separate slice for customers with under 30 days of
  history** (decided 30 Sep), so that blind spot is visible, not averaged away
- Language discipline still applies to fraud output: alert text describes what
  was observed ("first use of a device never seen for this customer, after 137
  days without activity"), never "fraud" as a conclusion (BR-406.2, NFR-16)

### ML stage 3 results (30 Sep) — input for the stage-4 decision

Test seed 20261001, thresholds from stage 2's validation split, full report in
`docs/ml/evaluation_v1.md`. Synthetic data only (TRD §10.6, L-01).

| | AML model (529 positive labels) | Fraud model (155) |
|---|---|---|
| LightGBM recall / look-alike labels flagged / control entities flagged | **100%** / 7 of 417 / 0 | **99%** (P05 38/40) / 27 of 417 / **1 of 830** |
| FRD default rules (offline) | 100% / 231 of 417 / 0 | 99% / 43 of 417 / 0 |
| Logistic regression | 98% / 39 / 0 | 97% / 77 / 6 |
| TRD §10.2 anomaly score | 12% / 59 / 0 | 3% / 14 / 0 |
| Background load (LightGBM vs rules) | 0.2 vs 28.8 entity-weeks a week | 0.08 vs 0.34 per 1,000 transactions |

What it means, honestly:
- **Recall is at the ceiling for every scorer built from the scenario
  definitions.** The FRD rules also reach 100%, because the generator builds
  each positive to meet its FRD §8 definition, and the test seed uses the same
  recipes. The model's measurable gain is **precision**: far fewer look-alikes
  and background flags than the rules at the same recall
- **Robustness: the models learn the typologies they are given, not
  "suspiciousness" in general.** Left out of training, patterns with a
  distinctive shape collapse (P02 11%, P06 0%, P10 0%, P04 13%, P05 0%, P03
  42%, P11 49%); those that share behaviour with a taught one survive (P01,
  P07, P08 100%, P09 96%, ATO 83% through P04/P05). Removing a pattern's own
  features barely matters (redundant features), except P05 (95% → 80%)
- **T-DET-CONTROL-01 fails for the Fraud model on the test seed**: one
  control-clean entity is flagged (one 839k payment at 04:00 to a first-time
  merchant, no device; score 0.29 vs threshold 0.18). Validation had flagged
  none. A threshold above it would cost one P05 detection; not adopted, since
  it would be tuning on the test set
- **The AML model flags 389 of 390 P11 senders** (participants sharing the
  funnel's device), left out of every count by the label policy. In the app
  they would be alerts; whether they are true positives is a label decision
- **The TRD's unsupervised FR-401 score barely detects anything here** (AP
  0.04): most scenario entities are quiet and have no baseline (NO_BASELINE,
  no score), and where it scores, deviation alone does not separate them
- Rows without a baseline (AML 67–72%, Fraud 38–43%): the models still detect
  there (AML 906/924 positive units flagged without a baseline, 9 of 100,638
  negatives), because absolute features carry them; reported as a limitation
  all the same. Under 30 days of history: 28/31 AML positive units flagged
- The takeover is flagged on its first row in all 60 cases; 9 of 30 ATO
  look-alikes are flagged too (dormancy + new phone is not enough to clear them)

### Generator 1.1.0 scenario artefacts (found 29 Sep, fix planned as 1.2.0)

Comparing the transactions inside each labelled positive window with ordinary
background traffic in the Full profile shows traces of *how* a scenario was
built, not of the behaviour it represents. A model would learn them:

| | background | P04 | P03 | P10 | P06 | P08 | P07 |
|---|---|---|---|---|---|---|---|
| transactions with no device | 5.5% | 98.6% | 87.8% | 86.5% | 80.1% | 73.0% | 69.2% |

Scenario rows are emitted without the entity's device (background only lacks
one 5% of the time, as a declared defect), and P03's inbound credit always
lands at 09:xx. Static customer attributes, ID numbering, amount cents and time
of day otherwise show no difference. Planned fix in generator 1.2.0: scenario
rows use the entity's own device, and the non-quarantining defects (missing
device, missing counterparty) apply to them at the declared rates.

**The check is automatic** (built 30 Sep; results in §5): every raw transaction column
(hour, weekday, channel, type, direction, missing counterparty, missing device,
last digits of the amount, …) is compared between scenario and background
transactions, and a column that differs strongly without being part of that
pattern's definition is flagged. It runs on 1.1.0 (the evidence) and on 1.2.0
(the proof it is clean); both results go into the report.

**Generator 1.2.0 scope (decided 30 Sep):** (1) the artefact fixes above;
(2) ordinary customers occasionally get a new device, so "new device" also
happens in legitimate traffic; (3) the ATO scenario, 60 in Full; (4) 30 ATO
look-alike edge cases; (5) `label_transactions.csv`, per-transaction ground
truth for the Fraud evaluation. Tiny and Small are refreshed in the same
commit (team rule).

### Generator 1.4.0 — every TRD §11.2 statement measured (30 Sep, done)

Directive: fix P10 as 1.4.0 and go through **every** behavioural statement in
TRD §11.2 at once, so 1.4.0 is the last generator change before training.
Measured on the training seed (full, 20260923) with the same script before and
after; "rule" figures use approximate FRD §8 default rules on the fs_v1
features, per entity over the whole period (generator QA, not the app's rules).

| TRD §11.2 statement | 1.3.0 | 1.4.0 | |
|---|---|---|---|
| Retail: "pembayaran bernilai kecil" | median 73k, 98.5% under 1M | median 104k, 98.3% under 1M | held |
| Retail: "yang sering" (activity per entity) | **flat**: mean 39.6, median 40, p99 72, CV 0.35; busiest 10% hold 16% | **heavy-tailed**: mean 27.6, median 16, p90 60, p99 179, CV 1.42; busiest 10% hold 40% | fixed |
| Retail: "top-up" | 25% of rows, 30% of them *outgoing*, amounts not round | 20%, all incoming, round to IDR 50,000, from 1–2 own accounts (median 1) | fixed |
| Retail: type mix and direction | 25% each type, 30% incoming for every type | 40% merchant (5% refunds), 25% P2P (40% received), 20% top-up (in), 15% bills (out, median 1 biller, p90 3) | fixed |
| Retail: "transfer ke sekumpulan counterparty kecil yang stabil" | regulars 3–8, but top-ups and bills drew from the same book | P2P out: median 5 counterparties over a median 7 transfers, 70% to repeat counterparties | fixed |
| Retail: "pengelompokan pada hari gajian dan akhir bulan" | 29.9% on paydays (uniform 16.4%), 13.6% month-end (11.3%) | 29.9%, 13.5% | held |
| Business: "pola settlement" | **none** | 35,635 weekly sweeps to one own bank account; median business sweeps in 81% of weeks | fixed |
| Business: activity | same as retail (mean 40.2) | mean 100.3 (3.6x retail), p99 538 | fixed |
| Business: "refund pada tingkat normal" | 1.0% reversed | 1.0% | held |
| Business: "basis pembayar yang luas" | 0.32 distinct payers per payment; the first payers dominated early months (P10 payer concentration on 116 ordinary businesses once evaluable) | 0.57; an established payer base from day one; 0 payer-concentration fires | fixed |
| Business: "nilai tiket yang konsisten dengan kategori" | 24.2% of business-weeks over 3x the band, 24.0% under 1/3; one business could be a hospital and a book store | 5.9% over, 1.3% under (all residual: fs_v1's band midpoint, see fs_v2 below); one MCC per business; paid within declared hours | fixed |
| P10 evaluable (30 txns in 30 days, FRD §8.10) | 0.4% of business-months | 14.0% | fixed |
| Control-clean: raises nothing (FRD §8.14) | 0 of 830 on every approximate rule | 0 of 830 | held |
| Edge: arisan (P02) | spread past the 7-day window; fires 0/30 | same | held |
| Edge: rekening uang sekolah (P11) | **generic**: 8 transfers | 30–60 payers, one fee, same names each month, spread over 12 days; fires 1/30 (FRD TD-P11-NEG-01) | fixed |
| Edge: penyalur payroll (P04) | on the 25th, but 6 generic transfers | 15–40 staff within 3 hours on the company's payday (23rd–28th, Friday before a weekend), two months; fires 24/30 | fixed |
| Edge: kios agen (P06) | round float top-ups; fires 25/30 | same, as top-ups | held |
| Edge: pedagang musiman (P07) | **missing** (generic transfers) | three weeks of 20–35 sales of IDR 2–6M from many buyers; fires 19/25 | fixed |
| Edge: pelajar lintas negara (P08) | family support, normal corridor; fires 0/25 | same | held |
| Edge: keluarga satu HP (P09) | **missing** (generic transfers) | 3–4 members at one address on one handset; the 4-member families fire (48/102 member entities) | fixed |
| Edge, FRD §8 expected FPs for the rest | P01, P03, P05, P10, P12 generic (6 transfers) | bonus/car down payment; salary IDR 20–80M passed to bills (fires 20/30); back from abroad (17/30); B2B supplier (21/25); shared given name (no rows) | fixed |
| Boundary cases | three IDR 100M deposits for every pattern but P02: on none of their thresholds, and P07 fires on them | on each pattern's own threshold, non-firing side: P01 exactly 100M on a thin history, P02 3x500M, P03 79%, P04 14 in a day, P05 89 days, P06 4 round, P09 3 entities, P11 7 senders; none for P07, P08, P10, P12 | fixed |
| TRD §11.1 total (target 420,000) | 405,945 (−3.3%) | 421,282 (+0.3%); test seed 421,456 | held |

Also fixed because the measurement exposed them: late arrivals were backdated
up to 100 days *before* the period (0.4% of rows), giving entities months of
empty "history" and false P07 spikes; dormancy scenarios on quiet customers
could follow no activity at all (P05 positives caught 39/40 → 40/40).

**Activity distribution (the specific check requested).** 1.3.0 was flat, as
above. 1.4.0 draws each entity's share of the same total from a lognormal
(σ = 1.0, mean 1, merchants x3). Effect on rows with a baseline (fs_v1,
training seed, NaN = gate closed):

| Rows without … | 1.3.0 | 1.4.0 |
|---|---|---|
| AML entity-weeks (total) | 197,903 | 149,115 |
| AML: own p95 (P01 relative, 20 txns in 90 days) | 70.1% | 67.1% |
| AML: FR-401 z-scores (30 txns over 30 days) | 76.0% | 72.0% |
| AML: P07 weekly baseline (6 weeks) | 25.3% | 26.5% |
| Fraud transactions: own p95 | 64.5% | 42.9% |
| Fraud transactions: p95 of the last 50 | 50.5% | 38.3% |
| Fraud transactions: device novelty (30 days) | 20.8% | 18.4% |

Per transaction, coverage improves a lot (transactions concentrate on active
entities with long histories); per entity-week only a little (most
entity-weeks belong to quiet entities). **Stage 3 still reports the rows
without a baseline as a limitation** (AML 67–72%, Fraud 38–43%), as directed.

**What still fires on unlabelled background (approximate rules):** P01 17
(all weekly settlement sweeps of IDR 100M+ by sole traders: FRD §8.1 lists
"konsolidasi batch settlement merchant"), P05 10 (quiet customers' natural
dormancy: "wallet musiman atau sekunder"), P07 12 ("pertumbuhan bisnis"),
P10 9 (all the ticket sub-condition, the fs_v1 band midpoint), P11 2, and P09
397 — every one a P11 participant (a sender sharing the funnel's device),
which stage 2 already treats as its own group. Approximate (entity, pattern)
pairs in total: 2,129 (1.3.0: 1,959) against TRD §11.1's 500–1,500 expected
alerts; the P11 participants are the bulk of the excess.

**Decision for the stage-2 gate — fs_v2 (decided 30 Sep: built as AS-04, the training data's median per MCC, not a configured band).** fs_v1's
TICKET_OVER_BAND divides by the *declared* band's midpoint (GT_1M → IDR 2M), so
a merchant whose MCC's ordinary ticket is IDR 4.5–9.5M (computers, precious
metals) looks 3x over band while behaving normally: the whole residual 5.9%
and all 9 background P10 fires. FRD §8.10 says "3x titik tengah **pita
kategori**", the category's band, not the declared one. Proposal: fs_v2 reads
an MCC category reference (typical ticket per MCC) as organisation
configuration, like `geo_list_v1`, and computes the ticket features against
it. The FRD gives no values for the category bands, so the reference would be
**our assumption**, flagged as such. Deciding before training avoids
retraining.

### Spec inconsistency found while building

TRD **§11.1** says "~600 duplicate source records" for entity resolution; the
**§11.5** table sums to **820** (200+150+180+40+250). The generator follows
§11.5 as the more specific. Flagged, not silently resolved.

### The structural question the documents don't cover

The mentor's Week-3 instruction was that **Group A builds the anomaly model and
Group B builds the dashboard** deciding what happens to an anomalous
transaction. **That split never happened — each group builds both engine and
UI.** This means FRD §6's A/B "Pemilik" column no longer describes reality, and
with it:

- FRD §13 and TRD §17 (the Week-4 integration contract, 13 sign-off items)
- 11 interfaces I-01…I-11 and bidirectional contract tests
- GATE 1, and dependencies DEP-03 through DEP-10
- the "Pemilik" column of the traceability matrix (FRD §14.2)

all have no counterparty. **This needs a mentor ruling, and it is due now** —
GATE 1 falls in Week 4.

Related: FRD §14.6 item **C2** asks the mentor to tick "the Must set is
achievable". It has never been filled in. 84 Must requirements were scoped
across *two* groups; one group doing all 15 domains doubles the load.

---

## 9. Confirmed rules (do not re-derive these)

- **P02 parameters** — as in §5 above. Confirmed by the user 2026-09-18, **not yet ratified by the mentor** (MQ-02)
- **Refresh token transport** — MUST be an HttpOnly cookie. An earlier draft used `localStorage` and was rejected as a TRD §12.2 violation
- **`audit_log.correlation_id`** — one shared ID chains detection run → alert → disposition → case
- **Disposition reason** — mandatory, ≥ 20 characters
- **Permission matrix** — verified against FRD §4.1: ROLE_DATA_OPS ingestion/detection; ROLE_TRIAGE disposition; ROLE_TRIAGE + ROLE_INVESTIGATOR case creation; all four roles read
- **Ingestion scope** — transactions only; customer/account are seeded master data

---

## 10. Running it

Use [ML_DATA_ENGINE.md](ML_DATA_ENGINE.md) for the current USD workflow.
The legacy generator/demo commands below document the earlier IDR stage;
running them would recreate data Jevon asked to remove. Seed users only for
a fresh setup; do not restore the old customer/account population.

```bash
cp .env.example .env
docker compose up --build
# backend :8000 (/docs, /health) · frontend :5173 · postgres :5432
```

The backend container runs `alembic upgrade head` before starting.

```bash
# dev users, one per role — password DevPassword123! (dev only)
docker compose exec backend python -m app.scripts.seed
#   dataops@ / analyst@ / triage@ / investigator@fcip.internal

docker compose exec backend pytest              # 226 tests
docker compose exec backend pytest -m slow      # NFR-05 + full-profile volume

# generate the full banking source dataset
docker compose exec backend python -m app.scripts.generate_raw_dataset --profile small
docker compose exec backend python -m app.scripts.load_raw_dataset --profile small
```

Tests run against a separate `<db>_test` database, truncated before every test.
The suite refuses to run if the target database name doesn't end in `_test`.
The test database is **dropped and rebuilt from the migrations at the start of
every run**, so an edited migration can never leave a stale schema behind.
Reference data a migration seeds (the P02 rule) is restored after every
truncate.

### Demo path (GATE 2, ~5 minutes)

Historical contract test: sign in as `dataops@` → upload the test-only
`tests/fixtures/transactions_contract.csv` (after explicitly preparing legacy
master data in an isolated test environment) from
Overview → **Run detection** → switch to `triage@` → open the CUST-006 alert →
escalate with a reason → **Open case from this alert** → click the correlation
ID to see the full chain in the audit trail.

Expected on the sample file: 29 rows, 22 accepted, 7 quarantined, then exactly
2 alerts.

---

## 11. What to build next

Ordered by what unblocks the most, and by what does *not* depend on unanswered
questions.

**Current priority (mentor directive, 29 Sep): the ML pipeline.** "Dataset
harus dalam bentuk enterprise, jadi butuh ribuan data. Data masuk model, lalu
di-training. Kalau sudah, dites pakai dataset baru, lalu dikembangkan ke live
monitoring." Plus a second directive: Fraud **and** AML must both be covered
(see §8, "Mentor directives"). Plan approved 30 Sep, stages: 1a generator
1.2.0 and 1.3.0 (**done 30 Sep**) · 1b feature library + leakage tests (**done 30 Sep**) ·
generator 1.4.0, TRD §11.2 in full (**done 30 Sep**) · fs_v2 (**done 30 Sep**) · 2 labels +
training (two models, **done 30 Sep**) · 3 evaluation per domain (**done 30 Sep**, results in §8) ·
4 integration, whose target is **§13 "Konsep produk"** (**first version done 6 Oct**: scoring in
the app, CF-05 (a) live and (b) built but DRAFT; still open: FR-405's approval flow, live mode,
package upload).

**Current authorised work (Jevon, 7 Oct):** prepare an upload → dashboard →
results mockup for mentor review, as described in §13. This approval covers
the mockup, not production implementation or activation of CF-05 (b). Jevon
then authorised a separate clean demo database and a fresh Full dataset for
manual upload through the existing website; its prepared state is recorded
in §13 and `docs/DEMO_FRESH_DATA.md`. Jevon subsequently explicitly
requested **"make over ui nya"**: the production UI refresh below is now
authorised and implemented, using the existing endpoints and roles.
Package upload, automatic scoring, live monitoring and CF-05 activation
remain outside this UI stage.

**Done in stage 4 (6 Oct):** the app's `transaction` table did not carry
`device_id`, `counterparty_country`, `transaction_type` or `merchant_id` (the
bridge dropped them), and the Fraud side cannot score without the device. The
ingestion contract and the table now carry them (migration 0007). Adding LightGBM to the backend image also
needs `libgomp1` in the Dockerfile (`python:3.11-slim` lacks it) — **done in stage 2**, because the
tests train models inside the container.

**Rule as data — stages 1–2 done, stages 3–4 DEFERRED (29 Sep).** Done: the
`rule` / `rule_version` / `simulation_result` tables with DB-enforced
immutability (migration 0005), and P02 moved to RUL-0001 v1 with every alert
naming its version (migration 0006). **Deferred by the mentor's directive
above**, not because of a blocker: stage 3 (rule CRUD + versioning endpoints,
FR-301/302) and stage 4 (simulation, FR-303). The schema for both already
exists, so resuming needs no migration. Decisions waiting for when it resumes:

- **Rule reference for P02.** TRD §18.8 (rule inventory) and the §8.6 example
  call P02's rule `RUL-0007`, with `RUL-0001` being P01. The seed uses
  `RUL-0001`; recommendation is to keep it (the inventory numbers read as a
  delivery-time history with gaps, not reserved numbers). Unconfirmed
- **Reason codes must be "unik dan terdaftar"** (FRD §5.3, guard on draft
  creation). FRD §8.1–8.12 give exactly one reason code per pattern, so stage 3
  should accept only the registered code for the pattern, not free text. With
  FR-301 AC2 that means at most one live rule per pattern
- **Simulation period ≤ 6 months** (FRD §5.3, guard DRAFT → IN_SIMULATION).
  Stage 4 should default to the last 6 months of data and reject longer. The
  5%-of-transactions volume cap (FRD §5.3 exceptions) belongs to FR-304, but
  the simulation result should already record the rate

**Safe to build now** (independent of MQ-01…MQ-10):
1. **Rule as data, stages 3–4** — deferred, see above
2. **Case lifecycle** (FR-804) and case queue (FR-808) — columns exist, endpoints don't
3. **Alert assignment** (FR-603) and SLA tracking (FR-607)
4. **DQ metrics** (FR-108) — the generator already produces the defects to measure

**Blocked on a mentor decision:**
- Maker-checker (needs MQ-04, plus 5 unbuilt roles) — prerequisite for GATE 3 and UAT-03/09/10/11
- Patterns P01, P03–P12 (P01 needs MQ-01; the rest need the rule-as-data decision)
- AI narrative (MQ-05), graph (MQ-06), screening review flow

**Structural debt to record, not necessarily fix:**
- ADR for the 3-service topology vs TRD §5.1's 11
- Alert/case state vocabularies are far narrower than TRD §17.2

---

## 12. Working conventions

- Reference the FRD/TRD **by section number**. If a number isn't verified from the PDF, say so explicitly rather than defaulting silently — this has burned the project before
- Staged review gates: each build stage is confirmed before the next begins
- **Never `git push`** — commits are local; Jevon pushes to GitHub himself
- **Completion reporting (Jevon, 7 Oct):** always provide the precise
  `git add` and `git commit` commands for the completed changes. For this
  session, including the mockup, fresh demo preparation and UI refresh, leave commit
  execution to Jevon; Codex does not execute the commit. Jevon continues to
  handle every push.
- A requirement without a test is not done (FRD §6 convention)
- Close each working session with a paste-ready Indonesian summary for the capstone report

---

## 13. Konsep produk — product concept (target for ML stage 4, not built)

Recorded 30 Sep from the team and the mentor. It is the reference for the ML
pipeline's integration stage. The complete upload-to-results journey remains
a target; the initial scoring and explanation surfaces are built (§5).

### Mentor-review mockup (approved 7 Oct)

Jevon approved creating a mockup of upload → dashboard → results to show the
mentor. It presents the proposed flow and uses clearly labelled synthetic
illustrative data. Approval does not authorise production package ingestion,
automatic detection, live monitoring, model or threshold changes, or
activation of `ML_SCORE`; CF-05 remains open and the rule remains DRAFT.
Any real measured pipeline figures used in the mockup must identify their
source and preserve the distinction between transactions, entity-weeks and
scenario labels. Production work requires its own stage selection; Jevon
later authorised
the existing-page UI refresh recorded below, without approving the full
package/live-monitoring concept.

### Fresh manual-upload demo (authorised 7 Oct)

Jevon approved zero operational data in the app and a newly generated Full
dataset for manual website upload. A separate database `fcip_demo_s20261007`
preserves the original `fcip` database; a private database/config backup is
under the gitignored `backend/local_backups/` directory. The four existing
users were copied with unchanged UUIDs and password hashes. Before upload,
transactions, quarantine, batches, alerts, cases and ML scores are zero;
master data is ready (11,200 customers, 13,455 accounts, 1,500 merchants,
11,932 devices). The existing trained models are registered ACTIVE with the
documented approval bypass, unchanged artefacts and thresholds, and no
retraining. P02 remains ACTIVE; `ML_SCORE` remains DRAFT pending CF-05.

The new dataset was generated **7 October, after model fit**, using unchanged
generator 1.4.0, Full profile, seed 20261007 and the preset reference date
2026-09-30: 421,746 raw transactions. This is separate from the original
training/test datasets generated on 30 September (§5). The upload adapter
`app.scripts.prepare_upload_csv` verifies the raw manifest and uses the
existing bridge projection, publishing two ordered CSV parts under
`backend/sample_data/raw/manual_full_s20261007_web/`: 313,720 and 108,026
rows, both below the existing 50 MiB limit, with matching projection/reassembly
SHA-256. All parts must be uploaded before detection because stored scores
are immutable. Ground truth is excluded. The current website accepts CSV,
not a ZIP package; model flags remain read-only for triage while CF-05 is open.
The prepared-state figures are not ingestion or detection results. Practical
steps, provenance, role logins and rollback: `docs/DEMO_FRESH_DATA.md`.

**Verification on a separate database (7 Oct):** both prepared files passed
the actual upload endpoints in 113.56 seconds for the full verification flow.
Part 1 accepted 306,718 / quarantined 7,002; part 2 accepted 105,646 /
quarantined 2,380, both COMPLETED. Total: 412,364 accepted, 9,382 quarantined
(3,190 invalid, 4,182 duplicate, 2,010 unknown-account rows), exactly matching
the offline loader. All accepted transactions and master attributes matched
the offline dataset. Detection produced 58 P02 alerts; AML scored 147,931
entity-weeks and flagged 1,933 (2,684 scores stored, including rule-alert
support); Fraud scored 412,364 transactions and flagged/stored 4,346. No
model alert was raised with `ML_SCORE` DRAFT. Data Ops disposition was denied
(403); Triage false-positive/escalate succeeded. All four live login requests
passed; the live Overview remained at zero operational records, and browser
checks of Data Ops/Triage controls passed without page errors. These are
isolated technical verification results recorded before Jevon's manual
upload; they do not describe the live database after later testing.

**Fresh post-fit evaluation:** the original models were also evaluated on
this seed's offline labels, without retraining or threshold changes. Owned
scenario recall is AML 517/517 (100%) and Fraud 153/155 (98.71%; two P05
misses); unit precision/recall is 98.50%/98.42% and 98.79%/98.44%. Both clean
control cohorts have 0/830 flagged entities on this seed, but look-alike
errors remain and AML flags 396/401 excluded P11 sender participants. All
ten model/reference checksums were preserved, and offline flags equal the
application run. Same-generator synthetic testing does not establish
real-world performance or replace the original holdout/robustness findings.
See `docs/ml/evaluation_manual_s20261007.md` for provenance and limitations.

### Production UI refresh (authorised and implemented 7 Oct)

Jevon explicitly requested a makeover of the running UI. Login, workspace
navigation, Overview, alert queue/detail, case detail, model flags and audit
now share a light/navy design, SVG icons, readable cards and responsive
scrollable tables. The mobile menu supports keyboard navigation, Escape,
focus restoration and a skip link. No frontend dependency was added.

Overview uses actual API counts, keeps AML entity-weeks separate from Fraud
transactions, and shows the existing model versions and thresholds. Data Ops
has CSV selection/drop, a 50 MiB client preflight matching the existing cap,
metadata fields, real pending states and batch results; detection remains a
separate manual action. Every part must be uploaded before detection.
Transactions have debounced search and paging; recent batches link to audit
and quarantine shows the retained validation reasons. No trend, estimated
progress percentage or severity/domain inference is fabricated.

The alert queue now pages through all results instead of stopping at 200.
Alert review retains trimmed reasons of at least 20 characters, Triage-only
disposition and existing case eligibility (FRD §4.1, FR-604/605/608/801).
Model flags remain read-only, with contribution explanations and AML/Fraud
unit tabs; audit uses applied filters for URL navigation and export. Permanent
FR-406 and synthetic-data captions remain visible (TRD §10.6, FRD L-01).
Generator, shared data, model artefacts/thresholds, backend contracts and
`ML_SCORE` DRAFT are unchanged. This restyle does not increase the FR count
or complete the package/live-monitoring concept. Direct PDF review confirms
FR-406/BR-406.1–2 (FRD p.70), L-01 (p.163) and TRD §10.6 (p.68–69).
The existing Overview/AlertList payloads and audit CSV do not yet carry the
synthetic warning as a field: the permanent frontend caption does not
complete that backend/export requirement, and it is not changed in this stage.

**Verification:** frontend TypeScript/Vite build and whitespace checks pass.
Playwright checks cover 64 empty-state role/route/width combinations (GET
fixtures, real authentication), 24 populated combinations using the QA clone,
320/390/768/1440 px, real alert pagination/status filters, keyboard model
contributions, model tabs/search, pending states, login/filter deep links and
audit paging. CSV preflight/multipart and upload/detection feedback use mocked
responses. Real isolated Triage disposition, trimmed 19/20-character boundary,
Investigator case creation and audit chain/export pass. The backend test and
Full scoring results above remain the preceding unchanged baseline. Temporary
QA servers are stopped after verification; the clone database is retained.

**QA isolation incident:** while testing upload feedback, a failed browser
interception allowed a dummy CSV to reach the live demo at **15:15:37 WIB
(08:15:37 UTC), 7 Oct**. Batch `BAT-000002`, `qa-transactions.csv`, id
`c207dfd5-9ccb-48df-8b76-fb23e0dd3ead`, completed with **3 rows read,
0 accepted and 3 quarantined** (two unknown accounts, one non-positive
amount); correlation `ce24ef64-401d-4dc7-8c47-33ae81a4a601`. It remains
recorded rather than deleting audit/data. Jevon was informed. His prior
`BAT-000001` had 306,718 accepted / 7,002 quarantined, and he had already run
detection on part 1 (37 alerts). The demo was not reset during the UI stage;
part-1 scoring is not the final full-dataset benchmark because scores are
immutable. All subsequent mutation checks use native QA frontend :5174,
API :8001 and clone database `fcip_ui_makeover_test`, with live :8000
requests blocked by the harness. This clone does not overwrite the demo.

### Upload mode (built first)

1. **Upload data.** The first screen is as simple as possible: one upload
   area, then straight to the dashboard
2. **Validation.** Broken rows go to quarantine and the count is shown
3. **Both models score the data**: Fraud per transaction, AML per
   entity-week, using the ACTIVE model versions. An upload **never retrains**
   a model (FRD §3.2: one reproducible offline fit, no automated retraining)
4. **Dashboard.** Transactions processed; flagged items split into Fraud /
   AML / Overlap; trend over time; score distribution
5. **Flagged list.** Each item opens a detail with the *reason*, i.e. the top
   contributing features (ADR-007), and the related transactions
6. **Triage decides.** False positive, or escalate into a case (the flow the
   app already has)
7. **Audit.** Every decision lands in the audit trail

### Live monitoring mode (after the app is complete; mentor directive)

- The system watches a stream of transactions for a period (e.g. 3 days),
  separates normal from flagged, and raises alerts
- For the demo: an accelerated replay, labelled as a simulation (TRD §2.2).
  Still to be confirmed with the mentor
- The database is loaded with history first: the FR-401 baseline needs up to
  90 days, and P02 a 7-day window
- The mentor's "alert to the admin" means the **Triage Analyst**, because
  ROLE_ADMIN may not act on alerts (FRD §4.1.1). A new alert needs an in-app
  notification
- The Fraud model is called per transaction as it arrives; the AML model runs
  in batch (e.g. nightly) over what has accumulated

### Principles that may not be broken

- Model output is advice. It never blocks or holds a transaction (NG-01).
  Alert text is descriptive and never concludes "fraud" (BR-406.2, NFR-16)
- Upload mode and live mode use **the same feature functions and the same
  models**

### What does "upload" upload? (design question)

Today `POST /ingestion/transactions` takes a transactions CSV only, an
unknown account sends the row to quarantine, and customers and accounts are
seeded master data (a documented simplification, §9). The models need
customers, accounts, devices and history. **TRD §6.1 already defines the unit
of ingestion as a file drop with a manifest** listing each file's name,
SHA-256 and record count, covering `customers.csv`, `accounts.csv`,
`devices.csv`, `transactions.csv` and the rest: a package.

| Option | For | Against |
|---|---|---|
| A. Transactions only, on master data already loaded (today) | Smallest change. Realistic for daily operation, where master data changes slowly. It is what live mode streams anyway | The first load needs another path (a script today). A new customer's transactions quarantine. Not a one-screen demo |
| B. A full package every time (TRD §6.1: manifest + all files) | Matches TRD §6.1 exactly. Self-contained. The bridge (`load_raw_dataset.py`) already projects it | Master data re-sent every batch needs upsert rules (changed KYC status, closed accounts). Full is ~85 MB: the upload size limit and a synchronous request (no worker, §4 deviation). Heavier validation |
| **C. One upload area that accepts either (recommended)** | A package (zip: manifest + files) for the first load or a master-data refresh; a transactions CSV or micro-batch after that. Live mode is a stream of the second kind. Keeps the one-screen front page | Two ingestion paths behind one drop zone. The package path is new work: master tables the app lacks (business customers, merchants, devices), upsert rules, per-file quarantine |

With C the package path verifies the manifest first (checksums,
`synthetic_declaration`, contract version), as the bridge does today, and
**rejects any ground-truth file** inside it (`labels.csv`,
`label_transactions.csv`, `generation_report.json`, `scenario_catalogue.md`,
`seeds.json`): the app must never see the answers, for the same reason the
model may not. A Full-size package is too large for one synchronous request;
the demo uploads a smaller one (Small, or a date slice), and the Full load
stays a command-line path until a worker exists. **Decided 30 Sep: option C.**
For the demo, Full is loaded by script; the on-screen package upload is for
Small or new data. The other conflicts below are accepted as analysed.

### Mapped onto today's app (input for stage 4)

| | Pages | Endpoints |
|---|---|---|
| **Reuse as is** | Login, CaseDetail, Audit | `/auth/*`; `POST /alerts/{id}/disposition`; `POST /cases`, `GET /cases/{id}`; `GET /audit`, `/audit/export`; `GET /ingestion/batches`, `/batches/{id}`, `/ingestion/quarantine`; `GET /transactions` |
| **Change** | Overview → role-aware home: the upload area for Data Ops, the dashboard for everyone. AlertQueue → filter by domain (Fraud / AML / Overlap) and source (rule / model), sort by score. AlertDetail → a "why flagged" block: top feature contributions, model version, FR-406's fixed caption | `POST /ingestion/transactions` → also carries `device_id`, `counterparty_country`, `transaction_type`, `merchant_id` (**mandatory** for Fraud). `GET /overview` → dashboard figures per domain, trend, score distribution, with the synthetic-data caveat as a payload field. `GET /alerts`, `/alerts/{id}` → domain, score, model version, contributions. `POST /detection/p02/run` → one detection run over rules and models (TRD A22 `POST /detection/runs`) |
| **New** | Notification bell; a live-monitoring page with a permanent simulation banner | `POST /ingestion/packages`; model registry (`GET /detection/models`, versions with the TRD §10.5 envelope); `GET /detection/scores`; tables `business_customer`, `merchant`, `device`, `model_version`, `ml_score` (+ per-feature contributions), `notification`; a replay runner for live mode |

### Where the concept meets the FRD/TRD

1. **A flagged list that triage disposes is an alert queue.** If model flags
   reach triage on their own (steps 4–6), a score raises alerts by itself.
   FRD BR-401.1 / BR-401.2 allow that only through an anomaly rule configured
   and approved via §5.3, and TRD §10.2 says the anomaly score creates no
   alert in the MVP (CF-05). Steps 4–6 as written are **CF-05 option (b)**:
   the `ML_SCORE` rule with reason code RC-ML-01 and, until FR-304 exists, the
   same documented maker-checker bypass as RUL-0001. Under option (a) the
   list is rule alerts carrying the score as a factor. **Direction (30 Sep):
   option (b), with (a) as the explanation on the alert detail**; see CF-05 in
   §8, awaiting the mentor's written confirmation. **Built 6 Oct** (Jevon's
   decision): (a) live, (b) as RUL-0002 seeded DRAFT, so activating it once
   confirmed is a state change, not a code change
2. **One front page for everyone meets RBAC.** Uploading is ROLE_DATA_OPS only
   (FRD §4.1.2; the permission matrix in §9); triage cannot upload. So the home
   screen is role-aware
3. **"Live monitoring" is a simulation in this MVP.** FRD AS-03, NG-06, §3.5
   and L-04, TRD §2.2: ingestion is batch; near-real-time is a scheduled
   micro-batch over a replay file, labelled as a simulation. Allowed, as long
   as the label is always visible
4. **A new-alert notification goes beyond FR-610's triggers** (assignment, SLA
   breach, returned case, approval request). The mechanism is FR-610's (in-app
   only, BR-610.2; no unmasked identifiers, BR-610.1); the trigger is an
   extension, or comes for free if new alerts are auto-assigned (FR-603 →
   FR-610 AC1). **Decided 30 Sep: the FR-603 route.** New alerts are
   auto-assigned, and the assignment notification (an official FR-610 trigger)
   tells the Triage Analyst; FR-610's triggers are not extended
5. **Words on screen.** "Fraud" and "AML" are fine as the name of the
   monitoring function that raised a flag, but a flag is described by what was
   observed and carries FR-406's fixed caption that it is an observation, not
   proof of wrongdoing (BR-406.1: the caption cannot be dismissed; BR-406.2:
   no "suspicious", "fraud" or "money laundering" on a signal; NFR-16)
6. **Every metric surface carries the synthetic-data caveat** as a payload
   field (TRD §10.6, FRD L-01), the dashboard's counts and score distributions
   included
7. **The scoring model version must be ACTIVE through maker-checker
   (FR-405).** Not built: the first model version is seeded ACTIVE with the
   same documented bypass as RUL-0001

---

## 14. Current handoff — source-based unsupervised replacement, 15 October 2026

### Authority and scope

Jevon explicitly requested deletion/replacement of the old dummy datasets,
source-based varied simulation at large volume, and a reusable standardization
engine after mentor feedback that large repeated amounts dominated the earlier
training. He then explicitly confirmed **unsupervised learning and USD**. This
supersedes the old supervised-training decision, generator freeze and shared
Tiny/Small retention for this replacement only. It also authorises using the
provided external dataset instead of FRD §3.3 CN-02's synthetic-only source
restriction; this is a recorded user-directed exception, not a claim that the
PDF was amended or the publisher/licence verified. Future generator changes
still follow the repository working rules. Jevon performs commit and push;
Codex supplies the exact commands and executes neither.

### Source and reusable engine

- Source: `backend/sample_data/raw/bank_transactions_data_2_augmented_clean_2.csv`,
  50,000 observations / 15 columns / 495 account identifiers; SHA-256
  `c4c44ae11496e31f6dea5126322463af719c0f175c6c2f7f0abbc15f96575b2a`.
  No verified target, ownership graph or counterparty network. Publisher URL,
  licence and augmentation lineage are unavailable. User confirms USD.
- **43,750/50,000 (87.5%) are date-only**, 6,250 have minute precision; all
  source timezones are unknown. Source ages/jobs conflict within accounts.
  Preserving these limits prevents invented clock/identity certainty (AS-07).
- `app/ml/behavioral/standardize.py` plus versioned profiles provides mapping,
  exact monetary parsing, validation, quarantine and original-row provenance.
  Missing values stay missing. A new schema needs an explicit mapping and
  semantic policy; this is reusable infrastructure, not automatic semantic
  discovery or production AutoML.
- `behavioral_v1` builds 32 AML account-week and 35 Fraud transaction features
  from available history. Source date-only observations become history after
  their day ends; gated baseline comparisons need 30 prior observations and
  30 observed days. Features do not infer unseen counterparties/countries/MCCs.
  FR-401 / TRD C-07 and §10.2 motivate history/feature explanations; the new
  subset does not claim full FR-401/graph implementation.
- Migration 0009 carries observed location, IP, login attempts, duration,
  balance, age/occupation, clock precision and timezone-known metadata.
  Batch normalization and the application use the same feature/scoring code.
  Legacy `fs_v2` stays available for historical regression, not new fitting.

### Data generation, fitting and frozen test

Original source accounts are partitioned before augmentation: 346 train
(35,662 rows), 74 validation (6,809), 75 test (7,529). Global generation
statistics use train only; each generated row records its actual parent in
`lineage.csv`. Generated account/transaction identifiers and source parent
sets are disjoint across splits. The explicit simulation includes low-value
bursts, session changes, dormancy, micro-splitting and direction-change proxies,
plus overlapping legitimate travel/device/shopping/payment lookalikes (AS-08).

Run `behavioral_s20261015` generates **1,000,000 training + 200,000 validation
+ 200,000 final-test rows**. Fits use original train observations plus generated
train observations, **1,035,662 inputs**, yielding 134,067 AML units and
1,035,662 Fraud units. Isolation Forest fits, vocabulary and imputation never
receive target/recipe sidecars. The original-source sparse/day-only history
and denser simulated histories are different distributions; the synthetic
windows are disjoint but this is not a strictly chronological split of all
original-source data.

Both models and validation cards were frozen at
`2026-10-15T12:54:27.284238+00:00`; test generation started after that at
`2026-10-15T12:54:27.284259+00:00`. Frozen hashes are checked after evaluation.
Only evaluation reads the generated answer sidecar, which encodes simulator
assumptions rather than verified crime. Threshold 0.5 was fixed without label
selection. A later small-amount reporting correction includes exact USD83.44
boundary values consistently; it changes no model/card/data/score/threshold.
Reports retain the correction and original private backup. See the
[dated evaluation](ml/behavioral_evaluation_20261015.md) and its compact JSON.

### Measured quality — not approved

Final synthetic test: AML precision **3.13%**, recall **62.28%**; Fraud precision
**2.25%**, recall **18.64%**. Small-amount Fraud (at most training q25,
USD83.44) precision **2.48%**, recall **32.76%**. On the unlabeled original
source holdout, flags cover 42.22% of AML units and 92.16% of transactions;
these are review loads, not accuracy. Three additional train-fitted prototypes
were assessed on validation only; precision/recall tradeoffs remained poor.
They were not promoted or evaluated on the final test. More synthetic rows
have not established reliable financial-crime precision.

`aml_if_v1` / `fraud_if_v1` are registered **DRAFT** in the live demo;
`aml_gbm_v1` / `fraud_gbm_v1` are **RETIRED** through audited transitions. No
model is ACTIVE. Cards/models remain immutable. New explanations are score
changes when replacing a feature with its training median: non-additive,
not TreeSHAP, log-odds, causal proof or fraud probability. UI displays the
learning type, currency, model lifecycle and absence of active ML scoring.
CF-05 remains open: `ML_SCORE` stays DRAFT, no independent ML alerts. P02 is
unchanged and IDR-only; no USD conversion or invented reporting threshold.

### Cleanup, upload and verification

154 old generated files (780,744,721 bytes) were deleted from the explicit
allowlist, including tracked Tiny/Small/sample and old local ML/manual corpora.
The source CSV/archive, code, reference configuration, model evidence, private
backups and Git history were not deleted. The retained 29-row contract fixture
is test-only; old-generator regression corpora are built in pytest temp paths,
not shared project datasets or new training inputs.

Old dataset tables were cleared in ten named local databases: `fcip`,
`fcip_demo_s20261007`, `fcip_feature_docs_test`,
`fcip_manual_full_s20261007_verify_test`, `fcip_prepare_upload_test`,
`fcip_test`, `fcip_ui_makeover_test`, `fcip_upload_regression_test`,
`fcip_demo_s20261007_test`, `fcip_behavioral_app_test`. No database was dropped
for this cleanup, no triggers/security were weakened, and no CASCADE was used.
Authentication, sessions, previous audit, model/rule versions and simulations
were preservation-checked; reset events were appended. Each DB reset is atomic;
the multi-DB command is sequential, not a distributed transaction. Reviewed
plans/execution proofs are private under
`backend/local_backups/behavioral_replace_20261015/`.

Live `fcip_demo_s20261007` starts with **0 transactions / 0 quarantine / 0 alerts
and 800 fresh USD account observation proxies** for Jevon's manual upload. The
single upload file is
`backend/ml_data/behavioral_s20261015/test_web/transactions_001.csv`:
200,000 rows, 38,293,500 bytes, SHA-256
`852625719bec3a9050418d4e219b9c617cd865435e08774e92071c70202e971a`.
With no ACTIVE model and P02 restricted to IDR, this upload checks ingestion,
not active USD ML detection. Do not interpret an empty flag list as safety.

An isolated new-data QA database, `fcip_behavioral_verify_test`, retains the
200,000 new rows used for technical verification: actual CSV endpoint accepts
200,000 / quarantines 0, all observed metadata matches, scoring flags match
offline exactly (2,270 AML; 16,336 Fraud), and no ML alert bypass occurs.
Its test-only ACTIVE registration proves parity, not approval for live use.
The run took 62.48 seconds locally. All 492 regular tests pass across full and
focused runs plus the host documentation check; all five slow checks and the
frontend production build pass. Test figures validate implementation, not
fraud detection quality. See [the engine guide](ML_DATA_ENGINE.md) and
[manual demo steps](DEMO_FRESH_DATA.md) for roles and commands.

A guarded read-only headless-browser check passes eight combinations: Data Ops
and Triage, Overview and Model signals, 1440/390 px. It verifies the zero-data
state, 800 proxies, DRAFT/RETIRED statuses, separate synthetic-validation values,
role-specific upload controls and no page overflow. No operational mutation
was attempted; authentication was allowed, with two expected fresh-profile
refresh 401 responses and no browser exceptions. Private harness, report and
screenshots are under the same local backup directory; no user browser profile
was used. The broader 7 October UI evidence remains historical (§13).

Final source-clock regression checks (63 focused backend cases) also pass:
transaction browse, alert evidence and the latest-transaction summary now carry
precision/timezone-known fields, tied to the displayed observation. Date-only
source values show only their date, and unknown wall clocks retain source time
instead of acquiring the viewer's offset. Legacy null metadata falls back to
a conservative date display. These changes do not alter model scores or data.

**Decisions taken independently for Jevon to check:** explicit canonical
profiles and anonymous account proxies; versioned validated JSON estimators;
median-replacement explanations; complete-record CSV splitting under 50 MiB;
test fixture isolation and reset-preservation checks; keep poor candidates
DRAFT and withdraw legacy scoring rather than publish unsupported precision.
No new mentor approval, model approval, CF-05 decision or real-world crime
label has been inferred. Engineering/data replacement is complete; the request
for reliable high-precision fraud/AML detection is **not achieved**.

---

## 15. Controlled offline retraining — 16 October 2026

Jevon explicitly approved every proposed step: source-only versus mixed
training, comparable validation, data/feature repairs, frozen selection, a new
final dataset and a report. This is offline research; no model registration,
activation, CF-05/P02 change, app database mutation or automatic commit/push.
Docker was not running, and the experiment used the host environment with the
same pinned numpy2.1.3/pandas2.2.3/sklearn1.5.2 versions. The existing generator,
source, 15 October datasets and model artefacts remain immutable.

`app/ml/behavioral/experiments.py` fits 16 Isolation Forests: full-view source
only and mixed controls, plus portable-view source-only/mixed/equal-origin fits
at subsamples 256/2048 for AML and FRAUD. Full mixed models reproduce both
15 October model text files **byte-for-byte**. Source-only fits use 35,662
source observations; mixed histories use 1,035,662 observations. Balanced
variants construct complete histories before sampling equal counts of source
and generated feature rows (59,256 AML / 71,324 FRAUD), rather than destroying
history by downsampling transactions first. All fits/vocabularies/imputation
exclude targets. Every fit finishes before validation answers are opened.

`research_features.py` adds a separately named research representation:
18 FRAUD / 15 AML features. Explicit precision/UTC-hour/history-age risk inputs are
removed; references use at least 30 strictly available prior observations and
include every oldest-boundary availability tie. They preserve the 30-day
observed-history gate and calendar-day exposure, with no invented order for
date-only rows. A review caught an identifier-order leak in an initial
reference cutoff; boundary-tie and latest-availability regressions now prevent
it. The original full feature representation is unchanged. These research
cards are not app-registration compatible; the serving contract is not silently
replaced. Reference design/selection parameters are AS-09, not FRD thresholds.

The fixed validation set is 200,000 generated rows plus 6,809 unlabeled source
rows, evaluated separately. The common small-amount slice uses source-TRAIN
q25 **USD 84.4325** (interpolated descriptive quantile, not a monetary/legal
threshold). Synthetic validation labels select among 64 model/threshold options
across the two units; target-free fitting remains unsupervised, while selection
is explicitly label-informed. Eligibility preserves 80% of reference total and
small-slice TP counts and does not increase source review load, then maximizes
F1/AP with deterministic ties. Validation has informed previous experiments,
so it is development data, not independent evidence.

Source-only full models flag almost all generated validation observations
(20,391/20,417 AML; 199,971/200,000 FRAUD), with synthetic precision 0.59%/0.98%.
Source-only training alone does not solve the cross-origin mismatch. Selected
portable mixed variants reduce source-validation review load from 44.22% to
13.67% AML and 93.74% to 28.99% FRAUD. These source counts are review load, never
source precision or false-positive rates because targets are unknown.

All initial input/manifest/code hashes are checked before and after selection.
The protocol, model text/cards, feature/evaluation code, input hashes and
selection are frozen at **2026-10-16T08:13:39.103675 UTC**. New 200,000-row test
generation starts at **08:13:39.348089 UTC**, seed `2026101601`, using the immutable
training fit profile. The old final test is never consulted by this runner.
All frozen hashes remain identical after evaluation. Fresh final source parents
are the same 75 already known from previous research, and generator recipes
are unchanged: the new stochastic draw does **not** establish independent real
fraud/AML accuracy. A known dormant-recipe gap/follow-up shortcut also remains
an explicit simulator limitation, rather than being erased to improve metrics.

| Fresh synthetic final unit | Mixed full reference P / R | Selected research P / R | TP / FP selected |
|---|---|---|---|
| AML account-week | 3.52% / 63.79% | 9.38% / 38.79% | 45 / 435 |
| FRAUD transaction | 3.28% / 22.56% | 6.71% / 22.98% | 441 / 6,136 |

Both columns above use the **same new test**, not 15 October's different final
sample. AML retains only 45/74 (60.8%) reference detections; small-slice TP also
falls 12→8. The 80% validation coverage safeguard **does not generalize** to this
final sample. This is a material failure; higher precision does not make the
AML operating point acceptable. FRAUD cuts assumed-background flags 12,768→6,136
with similar point recall; parent-cluster bootstrap recall difference spans
zero. Small-amount FRAUD precision 3.42%→8.31%, recall 32.18%→30.38%. Exact
counts and 300 paired source-parent bootstrap intervals are in the
[retraining report](ml/retraining_20261016.md), with compact JSON and all 64
validation candidate results in CSV. No parameters are changed after this test.

**Verification:** 20 new feature tests, 14 workflow tests and 8 integrity tests pass,
plus 62 existing relevant pure ML checks (104 focused checks across the runs).
They cover target isolation, train/validation ancestry, source metrics remaining
null, selection safeguards, boundary-tie symmetry, data/manifest tampering,
freeze-before-final ordering and immutable outputs. No DB/API/UI changes were
made, and the preceding 492-test app baseline was not rerun for this offline
module-only stage. New artifacts are under ignored
`backend/ml_data/retraining_s20261016` and `backend/ml_models/retraining_s20261016`;
public evidence/report is versioned in `docs/ml/`. The full run completed at
08:14:01.290099 UTC. All new models remain offline **DRAFT**.

**Decisions taken independently for Jevon to check:** preserve the generator;
repair feature availability/reference support in a separate representation;
predeclare equal-origin sampling, threshold grid and 80% coverage research rule;
use paired source-parent uncertainty instead of treating clones as independent;
retain poor final coverage honestly and stop tuning after the final draw. These
are research choices within the user-approved experiment, not model approval,
verified crime labels or mentor ratification. The experimental steps are complete;
reliable high-precision crime detection is still not achieved.

---

## 16. Source-cadence robustness and independent AML graph benchmark — 16 October 2026

**All five follow-up steps Jevon approved are executed. No better eligible
model was found.** [Full report](ml/robustness_20261016.md),
[results/hashes](ml/robustness_20261016.json),
[validation audit](ml/validation_error_audit_20261016.md) and
[external graph evidence](ml/aml_network_20261016.json) are versioned in docs.
Existing app/demo data, model registry, P02 and CF-05 are unchanged.

The new generator v2 retains actual source-parent calendar support, empirical
cadence, day/minute precision and unknown timezone. It creates 1M TRAIN,
200k validation and 200k fresh final observations. TRAIN has 9,702 proxy
accounts; validation/final each have 1,940, derived from disjoint 346/74/75
source parents. Median generated gaps are 12 days, not the old dense 180-day
population. These are account-heldout, overlapping-calendar simulations,
**not chronological holdouts or new independent customers**. Labels remain
simulated intervention/background assumptions; three benign/stress pairs are
observationally equivalent and cannot reveal unobserved criminal intent.

Six unsupervised models compare full/portable/audit-motivated relative views.
Three validation parent groups (25/25/24) keep all clones together. The new
AS-10 guard requires at least reference TP counts in all declared total,
low-amount, group, recipe and clock slices, with no increased FP/source flags.
Every alternative fails, so both units retain `mixed_full_256__auto`. This is
label-informed validation selection after all target-free fits, with an honest
reference fallback; it does not establish improved detection quality.

35 initial input/code/model/card/protocol/selection hashes are verified. Models
freeze at 08:52:55.849364 UTC; fresh final generation starts 0.123698 seconds
later, seed 2026101602. The run ends at 08:53:23.686445 UTC. Independent review
rebuilds every validation guard and final metric, confirming exact alignment;
all 52 prior protected research files still match, without old-final reads.

| New final | TP / FP / FN / TN | Precision / recall |
|---|---|---|
| AML, 160,270 account-weeks | 291 / 30,060 / 141 / 129,778 | **0.959% / 67.36%** |
| FRAUD, 200,000 transactions | 1,001 / 32,277 / 734 / 165,988 | **3.008% / 57.69%** |

Selected/reference are identical; the final guard passes by fallback. New
final precision cannot be compared directly with the earlier different-
generator final. Original unlabelled source-validation flags fall to 959/5,764
AML and 987/6,809 FRAUD; this is workload, not verified accuracy.

The independent IBM AMLSim v2.1 archive contains 885,744 actual simulator
sender–receiver edges and 20,000 accounts. Graph-only IF excludes amount and
SAR/GPML predictors, freezes before label evaluation, and uses fixed 0.5 plus
TRAIN q99. Its entire graph is one component; account/time separation retains
250,600 TRAIN and 33,744 holdout edges but excludes 601,400. Only 22 SAR edges
and zero complete patterns remain in holdout. Account/30-day-window precision/
recall at 0.5 is 0.336%/25.71%; complete-pattern recall is undefined. This arm
also fails to establish useful AML quality. The archive's generating commit
and separate data licence are unknown; the reference code is Apache-2.0 and
raw external data stays ignored. No edge is fabricated for the Kaggle source.

**159 focused tests pass**, including 55 new generator/audit/robustness/network
checks. No fresh full DB-backed app suite, frontend build, browser UAT or live
upload claim is made; Docker is unavailable. All research artifacts remain
local under ignored ml_data/ml_models roots; tracked evidence is aggregated.

**Own decisions:** AS-10 records generator/candidate/grouping/threshold choices,
recall-preserving fallback, unchanged old evidence, and graph partition limits.
**Capstone:** Evaluasi lebih ketat dan data lebih sesuai sumber, tetapi belum
ada model yang memenuhi peningkatan kualitas; semua kandidat tetap DRAFT.

---

## 17. Precision experiments and human-review readiness — 20 October 2026

[Report](ml/precision_20261020.md), [aggregated results/hashes](ml/precision_20261020.json)
and [24 validation options](ml/precision_20261020_candidates.csv) record this stage.
Six forests fit without targets; validation labels select candidates. No final
retuning, app/DB write, registration, promotion or CF-05 change occurs.

**AML:** All 885,744 supplied directed edges are retained in 12/6/6 chronological
30-day windows (444,325/220,467/220,952 transactions). This fixes the earlier
edge-cutting benchmark; all 19,999 final accounts were seen in TRAIN, so it is
known-account future evaluation. Only the reference retains validation coverage.
Final 117,039 account-windows: TP147 / FP21,561 / FN106 / TN95,225;
precision 0.677%, recall 58.10%. Complete pattern hits are 6/6 cycles, 14/14 gather-
scatter and 7/7 scatter-gather, meaning any endpoint flag at window end, not all
SAR edges caught or immediate interception. Uniform random flags at the same
workload expect 21.97/27 pattern hits; high pattern recall does not fix low
precision. Three boundary fragments are separate. There are zero low-amount
SAR positives at TRAIN q25 USD 47.83; that effectiveness remains unassessed.

The frozen selector omitted an explicit FP cap. A disclosed additive
post-freeze validation-only audit proves all 12 options already satisfy it;
eligibility/winner are unchanged. Frozen code remains intact; the audit does
not fit models or read new targets. All 26 protected hashes match.

**FRAUD:** Independent OpenML 1597 v1 supplies 284,807 published anonymized card
observations, opaque PCA components and supplied Class labels. Exact currency,
customer independence and upstream PCA fit scope are unknown. Metadata says
licence `Public` without a verified precise grant; raw data remains ignored.
The chronological 170,888/56,957/56,962 split preserves Time ties; Time and Class
are not predictors. Raw IF256/2048 and TRAIN-only population-peer IF2048 are
compared; no customer identities or fraud typologies are invented.

The selected peer model improves final precision 1.090%→2.018% and reduces FP
5,987→3,156, but TP66→65 and recall 88%→86.67%; low-amount TP38→37 at 5.48 unknown
source units also fails. Thus strict final coverage fails and all remain DRAFT.
An integrity-only reproduction corrects missing early model/card hashes,
explicitly reusing the same final. Model/profile/score bytes, selection and
metrics are identical; no changed fitting or threshold choice is hidden.
Initial code is archived and matches its original hash; its live module path
is superseded. The authoritative run verifies 15 files plus its frozen manifest.

**Review:** 300 blinded source-validation cases (150/unit; 74 flags + 76 nonflags per
unit), with inclusion probabilities, unresolved handling and UNKNOWN crime
outcomes. The offline HTML viewer exports the exact annotation CSV schema.
All 300 remain PENDING; anomaly-agreement and crime precision are unavailable.
Logical sealed-file separation is not encryption; no score/flag/stratum enters
the reviewer HTML. Day/minute precision and complete prior boundary ties remain
visible. Human labels must come from actual review, never model predictions.

**254 focused tests pass**, 95 new. Independent cross-reviews verify chronology,
metrics, blinding, exact score parity, both disclosed integrity corrections,
and historical 52/35/17 protected hashes. No full DB-backed app suite/frontend
build or visual browser QA is claimed; actual JavaScript and 300-row CSV import
round trip pass. Reproduce only in fresh ignored roots.

**Own decisions:** AS-11 covers temporal/public-source adapters, TRAIN-only peers,
strict recall guard, honest unknown outcomes and an offline reviewer workflow.
**Capstone:** Pipeline evaluasi dan alat review selesai, tetapi peningkatan
precision belum menjaga seluruh cakupan final; model tetap DRAFT dan review
manusia masih menunggu 300 penilaian.

---

## 18. Model lab: from labelled dataset to detection — 27 October 2026

**Authority.** The mentors' 27 Oct decisions, relayed by Michael (who works
with Jevon on this repository): the model lab is the intended framework;
uploads accept Parquet as well as CSV; CF-05 is answered **(b)** — a model
score raises alerts without a pattern rule, because fixed rules can be learned
and evaded by staying under their thresholds. Evaluation follows Jevon's
current protocol. Dataset licences stay open (asked later). Generator, shared
data, P02 and Jevon's research artefacts are unchanged.

**Fix on main.** `0010_roles_case_evidence` (Gabriel, 27 Oct) and
`0010_model_lab` (PR #2) both revised 0009, leaving two heads: `alembic upgrade
head` failed, so the backend container could not start and the suite could not
build its database. `0011_merge_lab_and_roles` joins them; it upgrades from an
empty database and from either half-applied state.

**Built** (branch `feat/lab-deploy`):
- Parquet for lab datasets, monitoring uploads and the regular transaction
  upload (`app/services/tabular.py`; migration 0012 adds `file_format` and
  renames `raw_csv` → `raw_file`).
- Reasons for every lab score (`app/ml/lab/scoring.py`): `linear_log_odds`
  (Logistic Regression, additive), `tree_shap_log_odds` (LightGBM),
  `median_replacement_score_difference` (Isolation Forest) — NG-07, BR-401.3.
- FR-405 approval for lab models: submit (Analyst), approve / return / suspend
  (MLRO, not the submitter), previous ACTIVE model retired; audit actions
  `ANOMALY_MODEL_VERSION_SUBMITTED/APPROVED/RETURNED/SUSPENDED/RETIRED` and
  `ANOMALY_MODEL_SELF_APPROVAL_REFUSED` (AS-14).
- Model alerts: the MLRO switches `ML_SCORE` (RUL-0002) on or off (AS-15).
- Scoring: `ml_scoring.py` verifies `LAB_*` artefacts by recomputing their
  definition hash and scores them on the same behavioral_v1 features built from
  the database; `ml_queries.py` and `/ml/models` show their definitions and
  explanation method.
- Monitoring uploads in a dataset's layout (`POST /lab/datasets/{id}/monitor`,
  Data Ops; AS-13), followed by P02 and model scoring.
- UI: seven-step lab page; alert queue labels `ML_SCORE` alerts "Skor model
  (tanpa rule pola)" with "Skor pemicu"; linear explanations on Model signals.

**Verified.** 769 backend tests pass (757 on main with the fix + 12 new), 5
slow deselected; frontend build passes. Browser walkthrough as Analyst → MLRO →
Data Ops → Triage: 100k-row Parquet training file (seed 20261026) → LightGBM
saved, submitted, approved with model alerts on → 30k-row Parquet monitoring
file for Sep 2026–Mar 2027 (seed 20261027): 29,512 accepted, 488 quarantined,
994 account proxies, 785 transactions at or above the threshold → 96 model
alerts and 12 P02 alerts in about 16 s; the alert detail lists each score's
feature contributions. A replaced active model was caught by the suite
(`uq_model_version_one_active_per_unit`) and fixed by retiring before activating.

**Limits.** Synchronous requests (about 25 s to train on 100k rows; files capped
at 500,000 rows); Fraud (per-transaction) unit only, no AML account-week lab
track; LightGBM scores are not calibrated probabilities (class weighting; the
sample's threshold is about 0.0036); synthetic-data figures only (L-01);
external dataset licences unresolved; rule maker-checker (FR-304) still unbuilt.

**Own decisions:** AS-12 to AS-15. **Capstone:** Lab model kini berjalan dari
dataset berlabel sampai alert: model disetujui MLRO, menilai data baru, dan
skornya membuat alert tanpa rule pola (CF-05 opsi b), dengan fitur penyumbang
pada setiap skor; hasil hanya berlaku untuk data sintetis.

---

## 19. Current application and Lab quality verified — 4 November 2026

Jevon requested an actual test after the team's changes on `main` at
`e4e3eb6727aeea10e9123e61081476eb46c78ae8`.
[Report](ml/current_quality_20261104.md),
[compact results](ml/current_quality_20261104_summary.json),
[technical checks](ml/current_quality_20261104_checks.json) and
[post-final diagnosis](ml/current_quality_20261104_diagnostics.json) are tracked.
No production code, generator/shared data, live DB, registry or rule state changes.

**Technical:** 838 regular + 5 slow existing tests pass on isolated temporary
PostgreSQL 16.15; both temporary servers stop cleanly. Frontend production build
passes. Eighteen new audit guard tests also pass (independently repeated),
making 861 distinct passing checks. An initial socket-URL/Alembic interpolation
setup error is resolved only in the temporary harness and is not counted as
838 functional failures. Warnings and log hashes are retained. Docker becomes
available after Jevon starts it, but no Compose services are running; the
live ACTIVE model registry is not inspected. No browser QA is claimed.

**Measured pipeline:** new 100k source → 98,318 usable / 1,682 quarantine. The
unchanged Lab defaults fit on 58,991 TRAIN rows, validate 19,664 and expose 19,663
internal-test rows. All three native fits finish. Validation AP chooses
LightGBM and native validation max-F1 fixes thresholds; an amount-only cutoff
is a separate diagnostic. Forty-one original protected hashes, model/contracts,
mapping and vocabulary freeze before generating another 100k draw. Final has
98,346 scored rows / 1,654 quarantine, 1,911 synthetic positives, no unknown
accepted targets, and 20 creation-time final-artifact hashes. No final tuning.

| Same fresh synthetic final | Precision | Recall | TP / FP / FN / TN |
|---|---:|---:|---|
| LightGBM, validation-selected | 98.56% | 89.38% | 1708 / 25 / 203 / 96410 |
| Logistic Regression | 93.22% | 84.20% | 1609 / 117 / 302 / 96318 |
| Isolation Forest | 18.97% | 41.60% | 795 / 3396 / 1116 / 93039 |
| Amount-only diagnostic | 5.46% | 82.68% | 1580 / 27337 / 331 / 69098 |

**Critical coverage:** LightGBM catches P04 1630/1652 (98.67%), ATO 78/234
(33.33%), P05 0/25. All 581 TRAIN positives are P04; ATO/P05 are zero, despite
their presence in validation/test and all requested whole-draw scenario
placements being fulfilled. P04 is 86.45% of final positives. Small ≤TRAIN q25
IDR78,189 has TP17/FP5/FN1/TN26,322 (P77.27%, R94.44%), but all 18 positives
are P04. Low-value ATO/P05 remain unassessed. The high aggregate precision
does not establish broad pattern coverage, real fraud or money laundering.

Actual final dates follow all TRAIN/validation observations, but 3,846 final
rows share the exposed internal-test calendar: accepted valid date defects
extend that test into October. No post-final filtering is applied. The new
draw is same-generator/recipe evidence, not independent real customers or
unseen typologies. Independent review recomputes 52 slice, 12 pattern and 24
negative-cohort results exactly and verifies all original hashes/checksums.

Application gaps from the read-through remain: exposed final metrics/multiple
threshold saves, mutable mappings without run snapshots, timestamp ties across
Lab splits, P02-only Lab/CLI monitoring versus the all-pattern endpoint,
historical flagged scores not restricted to ACTIVE model versions, and
incomplete investigation/evidence storage. Passing existing tests does not
mean these gaps are fixed. New audit code measures the unchanged pipeline.

**Own decisions:** AS-16 records fixed native measurement, a separately frozen
final draw, amount-only comparison, explicit unsupported slices and temporary
DB isolation. **Capstone:** Aplikasi lulus tes teknis; LightGBM presisi pada
simulasi P04, tetapi ATO/P05 belum tercakup. Distribusi label pada periode
TRAIN dan validitas evaluasi perlu diperbaiki melalui pekerjaan berikutnya;
model audit tetap offline, tanpa klaim kualitas produksi atau AML.

---

## 20. Lab evaluation, coverage retraining and monitoring repair — 4 November 2026

Jevon's “gas” authorises the proposed repairs after §19. AS-17–19 record the
research choices; the AML account-week Lab remains a later stage.
[Report](ml/lab_repair_20261104.md), [results](ml/lab_repair_20261104_results.json),
[technical checks](ml/lab_repair_20261104_checks.json) and
[independent verification](ml/lab_repair_20261104_verification.json) are current.

**Implemented:** migration0014 locks mapping/TRAIN share across exact-byte
duplicate sources, stores immutable run/model provenance and serialises one
final run/model/threshold choice before TEST reveal. Comparisons/thresholds
use validation only; legacy exposed results remain unchanged and labelled.
Whole availability ties stay in one chronological partition. Supervised fits
reject validation-positive categories missing TRAIN. The UI reflects these
states and reports validation coverage and the persistent selected final.

**Coverage:** separate `lab_behavioral_coverage_v1`, same Lab upload columns,
source250k seed2026110403 →150k actual TRAIN, 50k VAL, 50k internal TEST. Each
contains positive/benign/low-value ATO/P04/P05; actual TRAIN positives
1098/1088/1101. No quarantine or missing target. Source TEST support metadata
is inspected; TEST prediction metrics are not. Irregular history, label-neutral
channels/IDs, low tickets and benign counterparts include exact observable
counterfactuals. The IDR simulation does not convert the historical USD public
source or claim its labels. FRD §8.5 supports P05's dormancy/count branch.

**One-shot result:** three native fits, validation AP selects LightGBM, native
validation max-F1 threshold0.9003599144. Thirty-eight original expected hashes
and own frozen-manifest SHA seal before generating seed2026110404's100k final.
All100k score, with2107 positives; final2027–2028 follows both the new source
and original reference calendar. Selected TP2052/FP944/FN55/TN96949:
**P68.49%/R97.39%**, ATO673/697, P04684/715, P05695/695. Small≤TRAINq25
IDR61,504.655:TP1054/FP493/FN23/TN23036, **P68.13%/R97.86%**, all3patterns.
Pinned old LightGBM on these same rows:P36.99%/R13.91%,TP293/FP499. TP guards
pass but FP+445 means strict matched guard fails; no promotion or final tuning.

**Important limits:** 108/108 positive episodes hit, but104/108 benign episodes
also hit. FP includes498/511 exact and443/485 other benign event rows; only
3/86,621 ordinary background rows flag. Behavioral episode recognition is not
intent discrimination. Labels/prevalence are simulated, cases share recipes
and history can cross time partitions. No new AML target, live ACTIVE-artifact
test, calibrated probabilities or grouped app-alert benchmark. All new models
stay offline DRAFT. Final is exposed; reuse is not an unseen result.

**Monitoring:** CLI/Lab call the P01–P10 registry. Only ACTIVE model versions'
stored flags create new model alerts. Monitoring verifies/reuses the approved
Lab card's complete mapping; incompatible references or incomplete legacy
mapping provenance are refused without changing version state.

**Verification:** 913 distinct backend checks pass (887 regular+5 slow+1 later
generator check+20 new audit checks; repeated35-check preflight not double-
counted), private PostgreSQL16.15 stopped. Frontend build passes; no browser QA.
Actual offline protocol-to-report42.68s, not current UI latency. LR matrix
warnings are retained, with finite scores/parameters and independent parity
checks. No live DB migration, registration, model/rule activation, commit or
push. Normal deployment still needs migration0014. Old1.4/raw_contract/shared/
raw data and artifacts stay unchanged; archived0382821's11code hashes and old
report/model checksums match their original expectations. Old reproduction
requires that archive, not today's changed trainer.

**Own decisions:** AS-17–19. **Capstone:** Penguncian evaluasi dan cakupan TRAIN
diperbaiki; recall nominal kecil mencapai97,86% pada simulasi tiga pola. Presisi
naik terhadap model lama pada data final yang sama, tetapi false positive
bertambah dan lookalike sah masih sering tertandai. Model tetap offline DRAFT,
tanpa klaim akurasi fraud nyata atau pencucian uang.

---

## 21. Team-labelled learning exercise — 10 November 2026

Jevon's five Downloads files are read without executing their generator. His
clarification supplies team manual labels; the original guide's prohibition on
using the key is superseded by that instruction. Provenance remains user-reported
without an independent reviewer history. AS-20 records the explicit70/15/15
approval, input preservation, label semantics and limitations.
[Report](ml/team_review_20261110.md), [results](ml/team_review_20261110_results.json),
[checks](ml/team_review_20261110_checks.json) and
[verification](ml/team_review_20261110_verification.json) retain the evidence.

**Prepared:** exact one-to-one transaction_ref and account matching joins615rows
with73positive/542negative labels, no loss/quarantine, preserving original fields
and source hashes. `training_labeled.csv` adds category metadata only; reviewer
explanations/names/recipient relationships are not numerical model inputs.
The externally pinned import manifest SHA is99726eaed9d81461e9f79bf9bbef8c96d46b68dc61cdc6b7dd4babaa0fb3a481.

**Trained once offline:**430TRAIN(46positive),92VAL(12positive),93TEST(15positive).
All3native algorithms/eight groups/unchanged seed20261026; validation AP selects
LightGBM(.966667), validation max-F1 fixes threshold0.5038643408002007.28protected
input/code/model/choice hashes and the own manifest checksum seal before only
the selected saved model's TEST scores. TP10/FP0/FN5/TN78: **P100%/R66.67%**,
F1.80. Small≤TRAINq25IDR110,625:TP6/FP0/FN2/TN17, P100%/R75%,8positive rows.

**Interpretation:** ten flags with no FP in this small set do not establish a
perfect model or improvement over the large4November final. STRUCTURING3/6 and
VELOCITY7/9 are assessed; ATO/MULE/DORMANT have no positive TEST rows and null
recall. TEST support metadata was inspected before training and share choice,
not a fully blinded novel final. VELOCITY-2 crosses TRAIN/VAL;613/615rows lack
the history gate and channel/source recipes contain label shortcuts. DORMANT
does not certify observed90-day P05 inactivity. This is a small team-review
learning target on synthetic data, not verified fraud/AML quality.

**Verification:**25new pure guards pass, independently repeated, without DB
fixtures; independent preparation verifies every label/field/hash and confirms
reviewer-text poisoning leaves numerical features identical. Actual CLI exits0
in1.01s. LR fit/validation matrix warnings are retained; selected LightGBM scores
are finite. No nonselected TEST scores, post-TEST refit or threshold tuning.
No full app-suite/browser run is claimed for this new-script-only stage.

**No deployment change:** the new file is upload-ready for Lab with70%TRAIN,
but the offline artifact is not registered/activated. Old datasets/models and
original five sources stay unchanged. The250k/100k benchmark, separate AML Lab
stage and product backlog are unchanged. Jevon receives commit commands and
does commit/push.

**Own decisions:** stable-ID join/account checks, immutable provenance and
native validation selection; key and split explicitly approved by Jevon.
**Capstone:** Label tim digunakan untuk latihan615transaksi; precision100%
berdasarkan hanya10transaksi yang ditandai disertai recall66,67%. Sampel kecil
dan keterbatasan cakupan belum membuktikan kualitas produksi atau seluruh pola.

---

## 22. Mentoring update: reference labels and final backtest — 12 November 2026

Jevon relays Kak Gio's 08:39–08:40 messages: consider accuracy/recall, split 70%
training plus 15% testing and 15% final ground-truth/backtest, and establish the
fundamental definition of fraud. This is a mentoring discussion, not a new
experiment or permission to rewrite existing labels or generated data.

**Proposed interpretation:** the middle 15% is development validation when used
to choose algorithms, parameters or threshold. The last 15% is a held-out final
period evaluated after selection is frozen. This is already how the approved
10 November experiment uses 430 TRAIN / 92 VAL / 93 TEST. A ground-truth label is the
reference decision attached to an observation, not the name of a partition;
reference labels are needed in all three periods. Whether the target is
confirmed fraud or a review-worthy transaction must still be agreed with the
mentor. Current supplied flags represent team judgments on synthetic cases;
they do not independently establish confirmed financial crime.

**Current evidence:** TP10/FP0/FN5/TN78 implies accuracy 88/93=94.62%,
precision 10/10=100%, recall 10/15=66.67%, F1 0.80. The positive denominator is only 15;
five positives are missed. Final positive support is STRUCTURING 6 and VELOCITY 9;
ATO/MULE/DORMANT remain unassessed. These figures measure agreement with the
supplied reference labels, not real-crime accuracy. The final has already been
revealed; reshuffling these 615 rows does not create new independent evidence.

**Next proposed work, not yet executed:** agree a label rubric and target,
record indicator evidence/normal lookalikes/insufficient-evidence cases, obtain
independent reviewer decisions and reconcile disagreements, repair shortcut-
driven source coverage, and reserve new later whole episodes before final
evaluation. Keep chronology and prediction-time information limits. Predeclare
precision/recall by pattern and review-load criteria with the mentor; no numeric
production acceptance targets are invented. Dataset/generator changes remain
subject to Jevon's existing approval rule; no scope/stage order is changed here.

For unresolved cases keep `is_fraud` blank and store review status separately;
do not put `REVIEW`/`UNRESOLVED` into the binary label. The current normalizer
maps nonempty nonpositive values to 0. Altering that behavior is not part of
this mentoring record. Existing files/labels/model artifacts/DB remain unchanged.

Method references: [scikit-learn validation/test separation](https://scikit-learn.org/stable/modules/cross_validation.html),
[leakage prevention](https://scikit-learn.org/stable/common_pitfalls.html) and
[classification metrics](https://scikit-learn.org/stable/modules/model_evaluation.html).
These support the proposed evaluation interpretation, not mentor approval of a
new operational fraud definition.

**Decisions I took myself:** record the mentoring source and explain existing
roles/metrics without retraining or relabelling. **Capstone:** Arahan mentor
dipetakan ke alur 70/15/15 yang sudah ada; ground truth adalah label acuan, dan
hasil saat ini masih melewatkan sepertiga kasus positif. Prioritas berikutnya
menyepakati definisi target dan rubrik label sebelum eksperimen baru.

---

## 23. ML readiness safeguards and required data — 17 November 2026

Jevon authorises fixing the readiness gaps, prioritising ML transaction flags,
and asks what input is required. The first safeguards stage implements label
and inference validation, a Lab mapping UI with explicit negative choices and
a read-only development-data audit. [The guide](ML_READINESS.md) records required
data, the unresolved target/acceptance decisions and the remaining product work.
AS-25 records implementation choices; the definition of fraud/AML is not guessed.

**Label safety:** nonblank values outside the explicit binary target are refused
instead of becoming normal. Existing exact-binary mappings remain compatible;
custom labels need explicit negatives. Native missing/blank labels are excluded
from targets, unresolved statuses cannot be normal, and monitoring still ignores
answer columns. Existing mapping hashes and archived expectations are not rebased.

**Inference:** malformed artifacts, nonfinite thresholds/scores, wrong prediction
counts and incomplete/nonfinite explanations fail before that model's score
inserts. Valid prediction arithmetic and legacy finite score scales are unchanged.
No new feature set, threshold default, history-based suppression or calibration.

**Incremental alert evidence:** later same-day flags no longer disappear behind
an existing day-level key. An OPEN unlinked alert retains new references, its
original snapshot and audited duplicate counts. Reviewed or case-linked findings
are not edited; genuinely uncovered scores create a related new alert. Historical
scores are not repeatedly resurfaced as new findings. AS-15 grouping is retained;
this is not the complete global FR-310 hash-key/concurrency implementation.

**Data audit, not training:** [615-row report](ml/data_readiness_20261117.json)
uses the earlier approved 70/15/15 chronology. No quarantine/duplicates; TRAIN 430
has 46 positive/384 negative, but **0/430 TRAIN rows meet the existing historical
baseline gate**. TRAIN channels AGENT 5/5 positive, WEB 24/24 positive and
BANK_TRANSFER 24/24 negative show recipe-shortcut risks. Outcome/channel/category
diagnostics are TRAIN-only; later periods disclose row/time metadata only. Blank
targets remain as history in this audit; its population may differ from training.
There are no new prediction metrics, selected models or crime-quality claims.

**Technical verification:** a full 1,044-test backend run, including the five slow
checks, passes on a private PostgreSQL 16.15 cluster; frontend production build
passes. The 375 warnings include existing numerical/deprecation warnings and are
retained. No production browser QA or live model-registry inspection is claimed.
Final alert-path regressions and evidence are recorded in PROGRESS.
After the incremental-alert repair, 134 focused ML regressions pass, including 6 new
cases and 128 overlapping checks: 1,050 distinct checks across the full/focused runs.
Both private clusters stop cleanly. [Technical evidence](ml/readiness_20261117_checks.json)
records commands, logs/hashes, run ordering and the preserved warnings.

**Pending input:** choose review-worthy versus confirmed-crime target with the
mentor; provide reviewed synthetic legitimate lookalikes, complete prior history,
prediction-time account/recipient/session/business context, reviewer provenance
and operational acceptance criteria. The existing 615 rows are available; do not
request them again. Generator/shared-data changes still require a concrete
decision under AGENTS.md. AML account-week Lab and the existing product backlog
remain unfinished; this stage does not make FCIP ready for bank production.

**Decisions I took myself:** explicit negative mapping with narrow compatibility;
fail visibly on invalid predictions; descriptive TRAIN-only readiness diagnostics;
isolated test databases. **Capstone:** Pengaman label dan inference diperkuat serta
kekurangan riwayat dan bias sumber diukur. Pembelajaran ulang dan pembuktian
kualitas fraud/AML masih membutuhkan definisi target dan data review yang sesuai.

---

## 24. Fresh, beginner-friendly interface — 17 November 2026

Jevon requests a complete redesign while waiting for the ML input/target
decisions. This deliberately replaces the previous sparse forest interface.
The verified `ui-ux-pro-max` Minimalism & Swiss Style direction is adapted to a
calm cobalt/sky/white workspace and navy navigation, using existing local fonts
and SVG icons. [MASTER.md](../design-system/fcip/MASTER.md) is the design source.
AS-26 records the reversible UI choices and explicit authority.

**Experience:** Beranda explains the upload → check → review journey and separates
transactions, adding/checking data and records needing repair. Review presents
why flagged, observed facts and what to check before the human decision. ML
stories surface actual stored indicators and unknown history before the score/
cutoff; they do not invent behavioural baselines, currency or crime conclusions.
Original explanations, IDs, model contributions and configuration remain in
technical disclosures. Case/queue/status names are plain Indonesian. Scores
remain model values, not probabilities. Empty/unflagged/ACTIVE states do not
establish safety or quality (FR-308/406, BR-406.1, TRD §10.6, FRD L-01).

**Management:** Hasil otomatis separates transaction/weekly observations and
puts model versions behind optional details. Atur deteksi separates prepare/test
from approve/use, preserves form state and locks, explains validation/final
boundaries and gives a compact expandable mobile step list. Audit becomes a
readable timeline with the original trace filters and export. Login explains the
purpose and gives actionable Indonesian errors. `/guide` adds searchable plain
definitions and the beginner journey. Mandatory bilingual notices stay visible.

**Verification:** 14 pure explanation checks pass, including actual-only ML facts,
unknown/malformed observations, source-currency provenance and tiny/close score
display. 62 recorded browser checks pass: 40 populated route×viewport combinations
at 320/375/768/1024/1440 px plus input/role/guard/error/empty/mobile/keyboard checks.
Eleven selected token text/background pairs meet 4.5:1 contrast. TypeScript/Vite
production build passes; no new dependency or external font/image request is introduced.
[Evidence](ui_redesign_20261117_checks.json) and
[fixture screenshots](screenshots/redesign-20261117/checks.json) retain scope and
provenance. All displayed counts/model metrics in screenshots are invented QA
fixtures; zero test API requests reach the live service. Dedicated QA Chrome and
Vite are stopped. No full backend-suite rerun, real-bank UAT, independent novice
usability study or screen-reader certification is claimed by this UI-only stage.

**No ML experiment:** backend/datasets/models remain unchanged; no live DB query,
training, label/threshold change, activation or regulator/payment action. The
615-row source and its limitations, remaining product backlog and target/review
decisions in §23 remain current.

**Decisions I took myself:** task-based navigation and bilingual-safe plain copy;
grounded factor cards with optional technical details; cobalt/navy design tokens;
mobile progress disclosure and retained form state; isolated browser regression
checks. **Capstone:** Seluruh tampilan utama dirancang ulang agar pengguna baru
lebih mudah memahami alur, alasan penandaan dan tindak lanjut. Tampilan skor
dan indikator diperjelas tanpa mengubah hasil atau menyimpulkan adanya kejahatan.

---

## 25. ML input response and delegated research — 20 November 2026

Jevon answers the six readiness requests: `1` for item 1, a taxonomy/feature
proposal for item 2, existing AI-generated dummy client data for item 3, and
delegates researching/recommending items 4–6 because the domain is unfamiliar.
[ML_READINESS.md](ML_READINESS.md) retains the original questions and records
the working decisions, source links and remaining evidence gaps. AS-27 records
this authority and its limits, rather than claiming a mentor approved a target.

The first answer is interpreted as review-worthy, not confirmed crime. The
taxonomy is not a reviewed case collection. Recommend available-at-scoring
context, explicit missing-history/field limits, evidence-backed review records
and comparable precision/recall/false-positive evaluation. Preserve temporal
70/15/15 roles; the existing exposed final cannot become a new blind final.
No universal production percentage/capacity is guessed from foreign guidance.
New review-category names and feature preconditions are proposals, not changes
to existing binary mappings, models or scoring. Rules/model alerts remain
advisory; the proposal's auto-block/challenge action does not apply to FCIP.

Read-only inspection confirms `counterparty_ref` and `merchant_category` in the
615-row CSV, absent from its current Lab feature inputs; the CSV has no before/
after balances. The saved TRAIN-only audit records 0/430 baseline-ready rows.
This does not audit every existing project source or justify invented history.
PPATK, FFIEC, FINTRAC, BIS and scikit-learn primary references support the
methodology; project choices and source-specific limitations are distinguished
from legal requirements and from source authors' research results.

**Verification:** documentation consistency, changed local links and whitespace
checks; no application-test rerun is needed for prose-only changes. No training,
new metrics, data/label/generator change, DB access, model activation or scope/
backlog reorder. Missing reviewed/contextual evidence, independent final data
and future operational tolerances remain explicit limitations.

**Decisions I took myself:** AS-27 working target interpretation, point-in-time
feature feasibility, provenance rubric and comparative development recommendations.
**Capstone:** Arah pengembangan ML kini memakai target transaksi yang perlu
ditinjau, data dummy yang sudah ada dan rekomendasi dari sumber resmi. Riset
tidak menggantikan bukti yang hilang; belum ada klaim peningkatan model atau
kesiapan perbankan.

---

## 26. Optional transaction context and offline comparison — 20 November 2026

After §25's research response Jevon says "oke gas". AS-28 records this authority
for the existing-data development step. The Lab adds **Transaksi beruntun**,
**Hubungan lawan transaksi** and **Dana masuk dan keluar** as initially unchecked
groups. Eleven observations cover short-window counts/value, known-counterparty/
channel diversity and coverage, prior same-counterparty count/amount jump,
four-hour incoming/outgoing totals and ratio, and time since prior incoming.
Counterparty mapping now carries stable source references to monitoring; native
missing mapped cells do not become literal identifiers. No balance/ownership,
criminal purpose or multi-hop trail is invented. Base history gates stay intact.

The optional extension has a separate hashed vocabulary marker; legacy saved
models still compute their original values. Training, stored-artifact validation
and serving share reconstruction. Equal-time peers never become prior history,
and available day-only history makes possibly overlapping windows unknown.
Flow features require a mapped direction. Existing final-evaluation code locks,
permissions, model approvals and synthetic/advisory boundaries stay in force.

The checksum-pinned 615-row source is unchanged. Four predeclared variants ×
three native candidates fit offline on 430 TRAIN and compare on 92 validation
rows; 93 final rows are not scored. LightGBM wins validation AP in every variant.
Reference/context AP is 0.966667/0.966667; without channel-frequency features
0.946078/0.956667. Every selected default and matched operating point has
TP11/FP0/FN1/TN80: precision100% on only11 flags and recall91.67% of12 positives.
ATO4/5 and VELOCITY7/7 are the only positively supported validation families.
There is **no strict catch/FP improvement** and no independent final/bank claim.
The proposed probe amount-jump feature is all-missing in TRAIN and excluded;
context otherwise adds10 usable features (19→29). Historical sparse-baseline,
source-shortcut and review-provenance limitations remain.

[ML_READINESS.md](ML_READINESS.md) gives the reproducible command and limits;
[results](ml/transaction_context_20261120_results.json) preserve protocol/hashes.
[Replay verification](ml/transaction_context_20261120_verification.json) checks
all12 saved candidates' content, finite scores/contributions and original
validation confusion matrices without another fit, TEST scoring or DB access.
All1,071 backend tests, including5 slow checks, pass on verified private
PostgreSQL16.15;428 warnings are retained. Initial new-test expectations for
canonical nulls are corrected, with final full-suite evidence in
[the checks](ml/transaction_context_20261120_checks.json). The private socket-only
cluster stops cleanly. A simple causal oracle agrees on1,980 feature values;
15 frontend explanation tests and production build pass. No new browser QA,
large-context-feature capacity test or bank UAT is claimed.

All new research artifacts remain OFFLINE_DRAFT, with no live registry change,
activation, source relabelling, generator/shared Tiny/Small edit, live DB data change
or backlog reorder. Optional observations are implemented; sequence/graph,
funds matching, calibration, independent reviewed cases/final and operational
acceptance remain pending. Prior experiments are not rewritten.

**Decisions I took myself:** AS-28 opt-in versioned observations, causal/unknown
handling, explicit counterparty mapping, validation-only variants/ablation and
finite saved-artifact replay. **Capstone:** Sistem kini dapat mempelajari lebih
banyak hubungan transaksi yang datanya tersedia. Eksperimen belum meningkatkan
jumlah kasus tertangkap atau salah flag; seluruh kandidat tetap draft offline.

---

## 27. Palette and font alignment only — 1 December 2026

Jevon supplies a screenshot of v-teki.com and explicitly retains the current UI,
requesting colours and fonts only. UI/UX Pro Max is applied to this narrow scope;
AS-29 records the reversible choices. The public reference stylesheet identifies
Bodoni Moda/Inter and #051c2c navy. Existing cards/navigation/buttons move from
cobalt/pale blue to navy/neutral whites/greys; the existing login introduction
uses navy and white. No layout, copy, component hierarchy or interaction changes.
The browser theme and existing shield favicon are recoloured, not redesigned.

Two licensed variable WOFF2 files are self-hosted with preload/font-display swap;
monospace identifiers remain. Selected foreground/background pairs meet 4.5:1
for text and 3:1 for the checked control boundary. The selected muted grey is
slightly darker than the first candidate for contrast. No third-party runtime
font request, new font package or external image is needed. Natural line breaks
can differ with font metrics; existing font sizes/line heights stay unchanged.

Verification is in [the checks](ui_brand_20261201_checks.json),
[fixture screenshots](screenshots/brand-20261201/checks.json) and the updated
[design reference](../design-system/fcip/MASTER.md). A CSS parser confirms all
1,412 non-colour/non-font declarations plus selectors/media queries match HEAD
before this change. Sixteen selected contrast pairs pass. The existing 62
browser checkpoints pass with the two fonts loaded, across320/375/768/1024/1440
and landscape/reduced-motion states; every API response is intercepted fixture
data. The QA-only harness waits for the existing menu transition before keyboard
assertions; production focus/menu logic is unchanged. Production build passes.
No backend-suite rerun, live DB access, real-data browser UAT or full accessibility
certification is claimed for this appearance-only stage.

**Decisions I took myself:** AS-29 exact reference font identification, same-origin
licensed fonts, accessible derived neutral shades and colour-only component
token substitutions. **Capstone:** Warna dan font mengikuti referensi V-TEKI;
susunan UI, alur kerja dan hasil ML tetap sama.

---

## 28. Demo bundle, actual API rehearsal and menu explanation — 1 December 2026

Jevon requests demo data, operating steps and the meaning of Pengelolaan.
The current [demo guide](DEMO_FRESH_DATA.md) provides plain Indonesian steps
for Analyst → MLRO → Data Ops → Triage, exact UI labels and recovery paths.
Pengelolaan is the sidebar group containing Atur deteksi and Riwayat aktivitas;
it is not a clickable page or an Administrator-only permission. The dated
[October guide](DEMO_FRESH_DATA_20261015.md) remains an archive.

AS-30 records new demo generation through the existing unmodified coverage
generator. Learning/monitoring are 20,000 rows each, disjoint accounts/IDs, with
monitoring later than learning. The file for learning retains its 2145 simulated
positives and original bytes. Monitoring has 2200 positives in a separate key,
with label/category removed from the upload. All 20,000 observations in each
file validate, IDR/+07:00 retained. Targets are simulated ATO/P04/P05; no actual
counterparty, balances, account ownership or reviewer provenance is invented.

The new `package_demo_dataset` CLI checks source hashes, unique IDs, a one-to-one
scenario join, nonoverlapping observations and identical mapping/schema, and
refuses overwriting. Its job is conversion/packaging, not changing generation or
labels. Original datasets, enterprise 1.4.0, shared Tiny/Small and existing research
artifacts remain untouched. CSV/ZIP stay local under ignored ml_data; reproduction
commands and a portable guide accompany the archive.

Real FastAPI endpoints/migrations are rehearsed on a verified private PostgreSQL
cluster, stopped after verification. Native 70% split is
14,000 TRAIN/3,001 VAL/2,999 TEST because ties stay whole.
Defaults plus urutan/arus fit all 3 native candidates; validation AP selects
LightGBM and native default threshold 0.1852163641, frozen before its sole final
disclosure. Approval/activation is exercised only on this private DB. Monitoring
accepts 20,000 with 0 quarantine; 194 rule alerts, 267 grouped model alerts and 3,255
flagged transactions. Against the synthetic key: TP 2170/FP 1085/FN 30/TN 16715,
precision 66.67% and recall 98.64%. Validation P 64.10%/R 98.88%, selected final
P 68.09%/R 98.53%. These different populations are not compared to the 615-row
study or called independent bank evidence. Generator scenario coverage was
already known; no label/seed/threshold tuning follows the rehearsal result.

All 18 API checks pass, including real authentication, role denial, save/submit/
approval, monitoring, stored reasons, escalation, case creation, audit and
duplicate-upload rejection. Nineteen focused packaging/generator checks pass
(4 new). Existing numerical/deprecation warnings are retained. No frontend
change, new browser UAT, full backend-suite rerun, live DB access or live model
activation is claimed. [Checks and archive manifest](demo_20261201_checks.json)
record data hashes, environment, measurements and limitations.

**Decisions I took myself:** AS-30 separate synthetic draws, checksum-preserving
packaging, separate presenter key, native predeclared model selection and private
API rehearsal. **Capstone:** Dataset dan panduan siap memperagakan alur FCIP;
salah flag tetap terlihat dan seluruh keputusan demo dijelaskan sebagai simulasi.


---

## 29. Supplied V-TEKI company logo — 4 December 2026

Jevon requests the company logo from his `Downloads/Compro` folder. AS-31 records
choosing the original white-background `Logo V-TEKI HD.png`, copied byte-for-byte
to `frontend/public/brand/v-teki.png`. The original artwork, proportions, colours
and whitespace remain intact. A shared CompanyLogo image replaces the generic
shield in the sidebar and the desktop/mobile login identity slots. FCIP stays
visible as the product name. The home link includes both company and product;
meaningful alt text and explicit intrinsic dimensions accompany the image.
An 80 × 60 px contain box reserves space. No external image host is required.

The production build and all 15 explanation regressions pass. An isolated
browser rehearsal passes 64 checkpoints
(the existing 62 plus desktop/mobile company-logo checks), with image decoding,
original dimensions and 4:3 display checked throughout the responsive routes.
Phone/tablet/desktop, keyboard drawer interaction and landscape/reduced-motion
states pass; no runtime errors or live backend requests. A temporary derivative
of the existing runner writes a new evidence folder, leaving historical evidence
and the checked-in runner unchanged. As in the previous UI stage, it waits for
the drawer transition before asserting keyboard focus. Visual inspection covers
the home sidebar, desktop login and mobile login. The sidebar subtitle naturally
wraps beside the wider company mark. [Checks](ui_logo_20261204_checks.json) and
[preview](screenshots/logo-20261204/1440-beranda.png) record the result. No full
backend-suite rerun or real-data browser UAT is claimed for this logo-only change.

**Decisions I took myself:** AS-31 original white-background company asset,
self-hosted exact bytes, shared sidebar/login placement, fixed proportional box
and accessible company name. **Ringkasan capstone:** Logo resmi yang diberikan
Jevon kini tampil di sidebar serta halaman masuk desktop/ponsel; alur aplikasi
dan hasil model tetap sama.


---

## 30. Company README and deployment handoff — 4 December 2026

The company-facing README covers local installation, nine seeded demo logins,
and server deployment. `.env.example` derives the Compose database URL from a
single set of database credentials and explains the browser API URL, HTTPS
origin and per-installation secrets. The server override runs the API without
reload on loopback and keeps PostgreSQL on the Compose network. The frontend
receives only its browser API setting, and the backend readiness check waits
for migration and API startup before users are seeded. Seed logs omit credentials.
The requested agent and handoff files are untracked and kept as ignored local
copies. The existing Git history retains prior versions.

Isolated Docker installations verify local startup, all nine roles via login
and `/auth/me`, and idempotent seeding. The server override starts against a
separate new volume with generated secrets. Container inspection confirms port
bindings. API requests verify CORS and secure refresh cookie headers, and the
static build embeds its configured HTTPS API URL. This rehearsal uses loopback
HTTP requests with the example HTTPS origin. Company TLS and hosting remain
steps for the company's deployment team.

**Decisions I took myself** — AS-32 loopback defaults, a server Compose override,
static frontend build and retention of local assistant files.
**Ringkasan capstone** — Panduan serah terima merangkum aplikasi, sembilan akun
demo, pengaturan server, dan langkah menjalankan FCIP.


**Local build follow-up (AS-33).** The current README covers local setup,
seeding, Docker build, Vite production build and preview, alternate ports, logs
and a stop command that preserves the database volume. It pairs each of the
nine demo emails with the initial password. The environment template describes
localhost, and the server-only override from the earlier handoff is retired.
An isolated Docker project verifies startup, migration, seed and all nine API
logins. The preview serves the built assets and a nested route with SPA fallback;
switching back to the development frontend works. The alternate ports and API
origin are checked via rendered Compose configuration.


**In-repository `.env` follow-up (AS-34).** The company can copy the ready-made
`config/local/.env` from the checkout. Its values match the existing localhost
demo template. Fresh Docker startup, account seeding and demo login pass after
copying the file into the root of an isolated checkout. The current local app
uses its existing ignored `.env`.


**Investigation UI repair & end-to-end workflow polish (AS-38, 10 December 2026).**
Preserves the V-TEKI navy/neutral palette, Bodoni Moda/Inter typography, and existing
sidebar/card layout while fixing the 44 px `.review-finding` grid crush on Entity 360
and Case Detail evidence lists and polishing Screening, Graph, Entity 360, AI Narrative,
Regulator Report Draft, Case Queue/Detail, Audit Trail, and Guide into one connected
end-to-end flow. Reversible choices: default Entity 360 alert view shows 10 newest
findings with an expand-all toggle; Case Detail loads the embedded subject graph on
explicit user toggle to avoid extra `GRAPH_VIEWED` audit events on initial open;
regulator report draft lists subject screening states as sub-bullets under section 2
(using approved FR-508 states) so existing numbered sections remain stable.


**ML Lab 4-phase revision (AS-39, 16 December 2026).**
Implements reviewer feedback across four scoped areas (70/15/15 split & Val vs. Test
comparison with Confusion Matrix, train-only preprocessing & SMOTE/imbalance handling,
Fraud vs. AML context feature engineering, and interactive EDA & Data Cleansing) while
explicitly keeping single-file CSV/Parquet upload (no multi-file upload, auto-join, or
LLM mapping) and leaving the data generator and shared `Tiny`/`Small` datasets untouched.
Reversible heuristic choices (flagged as engineering defaults, not numbers from FRD/TRD):
- Protocol opened from `sealed_final_v2` to `open_comparison_v1` per reviewer request so
  Validation (15%) and Testing (15%) are compared per algorithm; training, preprocessing
  fit, resampling, early stopping, and default threshold selection remain strictly on
  Train/Validation (never Test).
- Stability/overfitting bands use heuristic `max(|ΔPR-AUC|, |ΔF1|)`: `<= 0.05` `STABLE`,
  `<= 0.10` `MODERATE_DRIFT`, `> 0.10` `OVERFIT_RISK`.
- Imbalance severity bands use heuristic positive-rate cutoffs: `< 1%` `EXTREME`
  (recommends `class_weight`), `< 5%` `HIGH` (recommends `smote`), `< 20%` `MODERATE`
  (recommends `class_weight`), `>= 20%` `BALANCED` (recommends `none`).
- One-hot encoding caps categorical expansion at top `12` training categories per column
  plus an `_OTHER` bucket; `imbalanced-learn==0.12.4` is primary for SMOTE/undersampling
  with a deterministic `NearestNeighbors`/NumPy fallback if an older container lacks the
  wheel.
- AML counterparty features (`DISTINCT_COUNTERPARTIES_W`, `COUNTERPARTY_COVERAGE_W`) are
  opt-in via vocabulary key `aml_counterparty_version = "aml_cp_v1"` so baseline
  `behavioral_v1` feature sets and existing tests remain unchanged.
- EDA missingness heuristics recommend `median` for numeric columns, `UNKNOWN` when
  categorical missingness is `>= 5%` (else `mode`), and `drop_rows` for required
  keys/timestamps/labels; saved `fitted_values` are frozen into `cleansing_config` and
  `model_card.training_data.cleansing_snapshot` and replayed identically on monitoring
  files without label columns (`0018_lab_eda_cleansing_context`).


**ML Lab Phase 5: Multi-Table Auto-Join & LLM Auto-Suggest (AS-40, 16 December 2026).**
Adds raw multi-table upload, auto-join, LLM-assisted join/mapping recommendation with
deterministic fallback, and multi-file label-free monitoring (`0019_lab_multitable_join`)
while maintaining 100% single-file backward compatibility and leaving the synthetic
generator and shared `Tiny`/`Small` datasets untouched. Reversible heuristic choices
(flagged as engineering defaults, not numbers from FRD/TRD):
- `guard_lab_dataset_contract()` allows updating materialized joined CSV bytes ONLY on
  multi-table datasets (`jsonb_array_length(source_files_meta) > 1`) when `join_plan`
  changes BEFORE any `lab_evaluation_protocol` or `lab_run` exists; single-file datasets
  and all post-training datasets remain strictly database-immutable (`LAB_SOURCE_IMMUTABLE`).
- Multi-table key inference samples up to `5,000` unique non-empty values per column,
  requires `>= 5%` value overlap and combined alias/overlap/uniqueness score `>= 0.30`;
  row-explosion protection deduplicates duplicate right-side keys (`keep="first"`) when
  estimated output exceeds `max(1.5 × left_rows, left_rows + 50)` or `MAX_ROWS`, always
  emitting explicit Indonesian warnings.
- Inference table matching resolves renamed files via exact stem, prefix containment,
  or column-schema Jaccard similarity `>= 0.45`, skipping `is_label_table=True` steps
  automatically and allowing an already-joined single monitoring file when all mapped
  feature columns are present.
- LLM auto-suggest sends strictly metadata + at most `5` sample rows (`<= 80` chars/cell)
  using `LAB_LLM_*` (or falling back to `NARRATIVE_LLM_*`), strips any hallucinated
  column/table names, and falls back deterministically to Indonesian/English banking
  heuristics if unconfigured, unreachable, or returning malformed JSON.


**ML Lab Phase 5 follow-up: In-Memory SQL Engine (`UNION ALL` + `JOIN`) & SQL Query Builder (AS-41, 16 December 2026).**
Implements mentor Ka Gio's clarification via `0020_lab_join_sql` (`join_sql` and
`inference_sql` columns on `lab_dataset`) and `duckdb==1.1.3` (with automatic Python
built-in `sqlite3` read-only fallback). Reversible heuristic choices (flagged as
engineering defaults, not numbers from FRD/TRD):
- `UNION ALL` event-table grouping triggers when two non-label tables both contain
  date + amount columns, have column-schema Jaccard similarity `>= 0.45`, and have
  transaction-ID key overlap `< 0.20` (disjoint event streams such as
  `mutasi_transaksi` + `mutasi_transfer`).
- Read-only SQL enforcement combines static AST/keyword validation (`SELECT`/`WITH`
  only, single statement, DDL/DML/file-read blocklist, 32 KB cap) with engine-level
  sandboxing (`SET enable_external_access = false` in DuckDB; `set_authorizer`
  allowing only `SELECT`/`READ`/`FUNCTION` in SQLite).
- Row-explosion deduplication is expressed transparently inside generated ANSI SQL
  using `ROW_NUMBER() OVER (PARTITION BY ...)` CTEs (`__fcip_rn = 1`), compatible
  with both DuckDB and SQLite.
- Custom edited SQL auto-adapts `inference_sql` by stripping label-table `JOIN`
  clauses and label-alias projections (while also letting analysts inspect or edit
  `inference_sql` directly in the UI before training locks it).
