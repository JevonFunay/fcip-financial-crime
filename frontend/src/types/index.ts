export type UserRole =
  | "ROLE_DATA_OPS"
  | "ROLE_ANALYST"
  | "ROLE_TRIAGE"
  | "ROLE_INVESTIGATOR"
  | "ROLE_SENIOR_INVESTIGATOR"
  | "ROLE_MLRO"
  | "ROLE_AUDITOR"
  | "ROLE_MANAGEMENT"
  | "ROLE_ADMIN";
export type AlertStatus = "OPEN" | "DISPOSED" | "ESCALATED";
export type CaseStatus =
  | "OPEN"
  | "IN_PROGRESS"
  | "PENDING_CLOSURE"
  | "CLOSED"
  | "REOPENED"
  | "ESCALATED"
  | "REFERRED";
export type DispositionDecision = "false_positive" | "escalate";
export type RuleState =
  | "DRAFT"
  | "IN_SIMULATION"
  | "PENDING_APPROVAL"
  | "ACTIVE"
  | "SUSPENDED"
  | "RETIRED"
  | "REJECTED";
// FRD §8.0 severity scale.
export type RuleSeverity = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
export type Direction = "CREDIT" | "DEBIT";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface AlertSummary {
  id: string;
  pattern_code: string;
  status: AlertStatus;
  customer_id: string;
  customer_ref: string;
  customer_name: string;
  reason: string;
  case_id: string | null;
  created_at: string;
  /** Highest stored model score for the entity over the alert's window (CF-05 option a). */
  model_score: number | null;
}

export interface TransactionOut {
  id: string;
  transaction_ref: string;
  account_number: string;
  transaction_date: string;
  timestamp_precision?: string | null;
  source_timezone_known?: boolean | null;
  amount: string;
  currency: string;
  direction: Direction;
  channel: string;
  counterparty_ref: string | null;
  description: string | null;
}

export interface TransactionRow extends TransactionOut {
  customer_id: string;
  customer_ref: string;
  customer_name: string;
}

export interface TransactionListResponse {
  items: TransactionRow[];
  total: number;
  limit: number;
  offset: number;
}

export interface QuarantineItem {
  id: string;
  source_file_name: string;
  row_number: number;
  raw_row: Record<string, unknown>;
  error_reason: string;
  created_at: string;
}

export interface QuarantineListResponse {
  items: QuarantineItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface OverviewSummary {
  customers: number;
  accounts: number;
  transactions: number;
  quarantined: number;
  alerts_open: number;
  alerts_escalated: number;
  alerts_disposed: number;
  cases: number;
  latest_transaction_date: string | null;
  latest_transaction_timestamp_precision?: string | null;
  latest_transaction_source_timezone_known?: boolean | null;
}

export type IngestionBatchStatus =
  | "REGISTERED"
  | "COMPLETED"
  | "NEEDS_REVIEW"
  | "FAILED";
export type AuditObjectType =
  | "ALERT"
  | "CASE"
  | "BATCH"
  | "DETECTION_RUN"
  | "AUDIT_EXPORT"
  | "RULE_VERSION"
  | "MODEL_VERSION"
  | "WATCHLIST_VERSION"
  | "SCREENING_RUN"
  | "SCREENING_RESULT"
  | "GRAPH"
  | "NARRATIVE";

export interface IngestionSummary {
  file_name: string;
  total_rows: number;
  accepted: number;
  quarantined: number;
  batch_ref: string | null;
  batch_status: IngestionBatchStatus | null;
  quarantine_preview: { row_number: number; error_reason: string }[];
}

export interface IngestionBatch {
  id: string;
  batch_ref: string;
  source_system: string;
  business_date: string;
  file_name: string;
  file_checksum: string;
  file_size_bytes: number;
  expected_records: number | null;
  status: IngestionBatchStatus;
  total_rows: number;
  accepted_rows: number;
  quarantined_rows: number;
  correlation_id: string;
  registered_by_email: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface IngestionBatchListResponse {
  items: IngestionBatch[];
  total: number;
  limit: number;
  offset: number;
}

export interface AuditEvent {
  id: string;
  correlation_id: string;
  actor_user_id: string | null;
  actor_email: string | null;
  actor_role: string | null;
  object_type: AuditObjectType;
  object_id: string;
  from_state: string | null;
  to_state: string;
  reason: string | null;
  created_at: string;
}

export interface AuditListResponse {
  items: AuditEvent[];
  total: number;
  limit: number;
  offset: number;
}

export interface AuditFilters {
  correlation_id?: string;
  object_type?: string;
  object_id?: string;
  actor_email?: string;
}

export interface DetectionRunSummary {
  pattern_code: string;
  detection_run_id: string;
  rules_evaluated: { rule_ref: string; version: number }[];
  alerts_created: number;
  alerts_already_existing: number;
  alerts: {
    alert_id: string;
    customer_ref: string;
    rule_ref: string;
    rule_version: number;
    txn_count_in_band: number;
    aggregate_amount: string;
    created: boolean;
  }[];
}

/** The exact rule version that raised an alert (FR-302), as it was then. */
export interface AlertRule {
  rule_id: string;
  rule_ref: string;
  version: number;
  state: RuleState;
  template_version: string;
  reason_code: string;
  severity: RuleSeverity;
  description: string;
  parameters: Record<string, unknown>;
  window_type: "ROLLING" | "CALENDAR";
  /** ISO-8601 duration, e.g. "P7D". */
  window_length: string;
}

export interface AlertDetail extends AlertSummary {
  correlation_id: string;
  rule: AlertRule;
  detection_details: Record<string, unknown>;
  disposed_by: string | null;
  disposed_by_email: string | null;
  disposed_at: string | null;
  disposition_reason: string | null;
  transactions: TransactionOut[];
  model_signals: ModelScore[];
  /** FR-406: shown with every model signal, never dismissible. */
  signal_notice: string;
}

/** One named feature behind a score; explanation_method determines its scale. */
export interface Contribution {
  feature: string;
  definition: string;
  value: number | null;
  contribution: number;
}

export type ModelUnit = "AML" | "FRAUD";

export interface ModelScore {
  id: string;
  model_version: string;
  unit: ModelUnit;
  customer_id: string;
  customer_ref: string;
  customer_name: string;
  as_of: string;
  transaction_ref: string | null;
  transaction_amount: number | null;
  score: number;
  threshold: number;
  flagged: boolean;
  contributions: Contribution[];
  feature_set_version?: string;
  explanation_method?: string;
  score_kind?: string;
  currency?: string | null;
  timestamp_precision?: string | null;
  source_timezone_known?: boolean | null;
}

export interface ScoreListResponse {
  items: ModelScore[];
  total: number;
  limit: number;
  offset: number;
  signal_notice: string;
  synthetic_notice: string;
}

export interface ModelVersionOut {
  id: string;
  version: string;
  unit: ModelUnit;
  state: RuleState;
  artefact_type: string;
  definition_hash: string;
  feature_set_version: string;
  threshold: number;
  trained_on: {
    generator_version?: string | null;
    profile?: string | null;
    seed?: number | null;
    [key: string]: unknown;
  };
  validation: {
    average_precision?: number | null;
    precision?: number | null;
    recall?: number | null;
    f1?: number | null;
    unlabelled?: Record<string, unknown>;
    synthetic_stress?: Record<string, unknown>;
    [key: string]: unknown;
  };
  created_at: string;
  synthetic_notice: string;
  explanation_method?: string;
  score_kind?: string;
  training_kind?: string;
  currency?: string | null;
}

export interface MlRunSummary {
  detection_run_id: string;
  models: {
    model_version: string;
    unit: ModelUnit;
    threshold: number;
    units_scored: number;
    units_flagged: number;
    scores_stored: number;
    observations_skipped_currency?: number;
  }[];
  ml_rule_versions_evaluated: string[];
  alerts_created: number;
  alerts_already_existing: number;
  seconds: number;
  signal_notice: string;
  synthetic_notice: string;
}

/** One run for rules and models (TRD A22). */
export interface DetectionRunAll {
  rules: DetectionRunSummary[];
  ml: MlRunSummary;
}

export interface AlertListResponse {
  items: AlertSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface CaseDetail {
  id: string;
  case_number: string;
  status: CaseStatus;
  correlation_id: string;
  opened_by: string;
  opened_by_email: string;
  assigned_to: string | null;
  assigned_to_email: string | null;
  closed_reason: string | null;
  closure_submitted_by: string | null;
  closure_submitted_by_email?: string | null;
  closure_approved_by: string | null;
  closure_approved_by_email?: string | null;
  created_at: string;
  updated_at: string;
  alerts: AlertSummary[];
}

export interface CaseSummary {
  id: string;
  case_number: string;
  status: CaseStatus;
  opened_by_email: string;
  assigned_to: string | null;
  assigned_to_email?: string | null;
  closed_reason?: string | null;
  created_at: string;
  updated_at: string;
  alert_count: number;
}

export interface CaseListResponse {
  items: CaseSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface EvidenceItem {
  id: string;
  case_id: string;
  uploaded_by_email: string;
  evidence_type: "DOCUMENT" | "SCREENSHOT" | "NOTE" | "EXTERNAL_LINK" | "OTHER";
  file_name: string;
  file_hash: string | null;
  file_size_bytes: number | null;
  description: string | null;
  created_at: string;
}

export interface EvidenceListResponse {
  items: EvidenceItem[];
  total: number;
}

export interface EntitySearchItem {
  id: string;
  customer_ref: string;
  full_name: string;
  entity_type: "INDIVIDUAL" | "BUSINESS";
  alert_count: number;
}

export interface Entity360 {
  profile: { id: string; customer_ref: string; full_name: string; entity_type: "INDIVIDUAL" | "BUSINESS"; country: string | null; date_of_birth: string | null; id_number_masked: string | null };
  accounts: { account_number: string; account_type: string; currency: string; status: string; transaction_count: number }[];
  transactions: {
    transaction_count: number; first_transaction_at: string | null; last_transaction_at: string | null;
    flows: { currency: string; direction: string; transaction_count: number; total_amount: string }[];
    top_channels: string[];
  };
  recent_transactions: { id: string; transaction_ref: string; account_number: string; transaction_date: string; amount: string; currency: string; direction: "CREDIT" | "DEBIT"; channel: string; counterparty_ref: string | null; description: string | null }[];
  alerts: AlertSummary[];
  alert_counts: { total: number; by_status: Record<AlertStatus, number> };
  cases: { id: string; case_number: string; status: CaseStatus; alert_count: number }[];
  notice: string;
}

export interface CaseReportDraft {
  case_id: string;
  case_number: string;
  status: CaseStatus;
  generated_at: string;
  outcome: "NOT_SUSPICIOUS" | "REPORT" | null;
  ready_for_review: boolean;
  disclaimer: string;
  text: string;
}
