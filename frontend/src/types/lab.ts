// Model lab (framework prototype): mirrors backend/app/schemas/lab.py.

export type LabModelKind = "supervised" | "unsupervised";
export type LabContextType = "FRAUD" | "AML";
export type LabCategoricalEncoding = "frequency" | "one_hot";
export type LabScaler = "standard" | "robust" | "minmax" | "none";
export type LabImbalanceStrategy = "none" | "class_weight" | "smote" | "undersampling";
export type LabCleansingAction = "none" | "median" | "mean" | "mode" | "UNKNOWN" | "drop_rows";

export interface LabContextSpec {
  key: LabContextType;
  label: string;
  unit_label: string;
  summary: string;
  focus_typologies: string[];
  default: boolean;
}

export interface LabFeatureRecommendation {
  context_type: LabContextType;
  recommended_groups: string[];
  unavailable_groups: string[];
  reasons: Record<string, string>;
  summary: string;
}

export interface LabEdaNumericStats {
  min: number | null;
  q25: number | null;
  median: number | null;
  mean: number | null;
  q75: number | null;
  max: number | null;
  std: number | null;
}

export interface LabEdaColumnProfile {
  column: string;
  mapped_field: string | null;
  inferred_dtype: "numeric" | "datetime" | "categorical" | "identifier" | "empty";
  total_rows: number;
  missing_count: number;
  missing_pct: number;
  unique_count: number;
  cardinality_ratio: number;
  numeric_stats: LabEdaNumericStats | null;
  top_values: { value: string; count: number; pct: number }[];
  recommended_action: LabCleansingAction;
  recommendation_reason: string;
}

export interface LabEdaReport {
  total_rows: number;
  total_columns: number;
  duplicate_rows: number;
  duplicate_ref_rows: number;
  total_missing_cells: number;
  missing_cells_pct: number;
  columns_with_missing: number;
  columns: LabEdaColumnProfile[];
  readiness?: {
    version: string;
    review_items: string[];
    imbalance?: LabImbalanceDiagnosis | null;
    train_label_counts?: Record<string, number> | null;
  } | null;
  imbalance?: LabImbalanceDiagnosis | null;
}

export interface LabCleansingConfig {
  drop_duplicates: boolean;
  duplicate_subset?: string[] | null;
  column_actions: Record<string, LabCleansingAction>;
  fitted_values?: Record<string, string>;
  context_type?: LabContextType | null;
}

export interface LabCleansingReport {
  applied: boolean;
  rows_before: number;
  rows_after: number;
  duplicates_removed: number;
  rows_dropped_missing: number;
  cells_imputed: number;
  fitted_values: Record<string, string>;
  per_column: { column: string; action: string; affected_rows: number; fill_value: string | null }[];
}

export interface LabEdaResponse {
  dataset_id: string;
  dataset_name: string;
  context_type: LabContextType;
  cleansing_config: LabCleansingConfig | null;
  eda: LabEdaReport;
}

export interface LabCleansingResponse {
  dataset: LabDataset;
  cleansing_report: LabCleansingReport;
  eda: LabEdaReport;
}

export interface LabOptionSpec {
  key: string;
  label: string;
  description: string;
  default: boolean;
}

export interface LabImbalanceDiagnosis {
  positives: number;
  negatives: number;
  total: number;
  positive_rate: number;
  imbalance_ratio: number | null;
  ratio_label: string;
  severity: "BALANCED" | "MODERATE" | "HIGH" | "EXTREME";
  severity_label: string;
  recommended_strategy: LabImbalanceStrategy;
  recommendation_reason: string;
}

export interface LabFieldSpec {
  key: string;
  label: string;
  required: boolean;
  help: string;
}

export interface LabFeatureGroup {
  key: string;
  label: string;
  description: string;
  default: boolean;
  features: string[];
}

export interface LabModelSpec {
  key: string;
  name: string;
  kind: LabModelKind;
  description: string;
  default: boolean;
}

export interface LabOptions {
  fields: LabFieldSpec[];
  feature_groups: LabFeatureGroup[];
  feature_groups_by_context?: Record<LabContextType, LabFeatureGroup[]>;
  context_types?: LabContextSpec[];
  models: LabModelSpec[];
  categorical_encodings?: LabOptionSpec[];
  scalers?: LabOptionSpec[];
  imbalance_strategies?: LabOptionSpec[];
  max_upload_bytes: number;
  min_per_class: number;
  synthetic_notice: string;
}

export interface LabSuggestion {
  fields: Record<string, string>;
  label_column: string | null;
  positive_values: string[];
  negative_values: string[];
  category_column: string | null;
  date_format: "iso" | "month_first";
  default_currency?: string | null;
  low_cardinality: Record<string, string[]>;
}

export interface LabSourceFileMeta {
  table_name: string;
  file_name: string;
  file_format: string;
  file_sha256: string;
  file_size_bytes: number;
  row_count: number;
  columns: string[];
  role_guess: string;
  storage_relpath?: string | null;
}

export interface LabJoinStepIn {
  left_table: string;
  right_table: string;
  left_key: string;
  right_key: string;
  join_type: "left" | "inner";
  is_label_table: boolean;
  reason?: string | null;
}

export interface LabJoinStep extends LabJoinStepIn {
  estimated_cardinality?: string | null;
  key_overlap?: number | null;
  left_coverage?: number | null;
  rows_before?: number | null;
  rows_after?: number | null;
  matched_rows?: number | null;
  match_rate?: number | null;
  added_columns?: string[];
  renamed_columns?: Record<string, string>;
  explosion_prevented?: boolean;
  right_duplicates_removed?: number;
  warning?: string | null;
}

export interface LabJoinPlan {
  base_table: string;
  union_tables?: string[];
  steps: LabJoinStep[];
  unjoined_tables: string[];
  source: string;
  warnings: string[];
  result_rows?: number | null;
  result_columns?: number | null;
  sql_engine?: string | null;
  custom_sql_mode?: boolean;
  join_sql?: string | null;
  inference_sql?: string | null;
  revision?: number;
}

export interface LabJoinPlanIn {
  base_table?: string;
  union_tables?: string[];
  steps?: LabJoinStepIn[];
  custom_sql?: string | null;
  inference_sql?: string | null;
  source?: "manual" | "manual_sql" | "heuristic" | "llm";
}

export interface LabJoinPlanOut {
  dataset: LabDataset;
  join_report: {
    applied: boolean;
    base_table: string;
    union_tables?: string[];
    tables_joined: string[];
    skipped_steps: { right_table: string; reason: string }[];
    result_rows: number;
    result_columns: number;
    warnings: string[];
    sql_engine?: string;
    join_sql?: string;
    inference_sql?: string;
  };
}

export interface LabLlmSuggestOut {
  dataset_id: string;
  source: "llm" | "heuristic";
  model_id: string | null;
  fallback_reason: string | null;
  summary: string;
  mapping: LabSuggestion;
  join_plan: LabJoinPlan | null;
  join_sql?: string | null;
  inference_sql?: string | null;
  field_reasons: Record<string, string>;
  sample_rows_sent: number;
}

export interface LabMappingIn {
  fields: Record<string, string | null>;
  label_column: string;
  positive_values: string[];
  negative_values?: string[] | null;
  category_column: string | null;
  date_format: "iso" | "month_first";
  default_currency: string | null;
}

export interface LabValidation {
  total_rows: number;
  accepted: number;
  quarantined: number;
  quarantine_reasons: { reason: string; rows: number }[];
  usable_rows: number;
  missing_label: number;
  excluded_other_currency: number;
  positives: number;
  negatives: number;
  positive_rate: number;
  currency: string;
  date_from: string | null;
  date_to: string | null;
  accounts: number;
  timestamp_precision: Record<string, number>;
  category_counts: Record<string, number> | null;
  notes: string[];
  ready: boolean;
}

export interface LabRunSummary {
  id: string;
  created_at: string;
  seconds: number;
  best_model: string | null;
  models: string[];
}

export interface LabEvaluation {
  state: "UNCONFIGURED" | "SEALED" | "REVEALED" | "LEGACY_EXPOSED";
  protocol_id?: string | null;
  source_sha256?: string;
  mapping_sha256?: string | null;
  train_share?: number | null;
  final_run_id?: string | null;
  model_key?: string | null;
  threshold_index?: number | null;
  version?: string | null;
  evaluated_at?: string | null;
  selected_final?: {
    model_key: string;
    version: string;
    threshold_index: number;
    at_threshold: LabTestResult;
    by_category: { category: string; positives: number; caught: number }[] | null;
  } | null;
}

export interface LabDataset {
  id: string;
  name: string;
  file_name: string;
  file_sha256: string;
  file_size_bytes: number;
  file_format: "csv" | "parquet";
  row_count: number;
  columns: string[];
  preview: Record<string, string>[];
  suggestion: LabSuggestion;
  mapping: LabMappingIn | null;
  validation: LabValidation | null;
  status: "UPLOADED" | "MAPPED";
  context_type?: LabContextType;
  cleansing_config?: LabCleansingConfig | null;
  source_files_meta?: LabSourceFileMeta[] | null;
  join_plan?: LabJoinPlan | null;
  join_sql?: string | null;
  inference_sql?: string | null;
  has_eda?: boolean;
  feature_recommendations?: Record<string, LabFeatureRecommendation>;
  uploaded_by_email: string | null;
  created_at: string;
  runs: LabRunSummary[];
  evaluation: LabEvaluation;
  imbalance?: LabImbalanceDiagnosis | null;
}

export interface LabRunIn {
  feature_groups: string[];
  models: string[];
  train_share: number;
  categorical_encoding?: LabCategoricalEncoding;
  scaler?: LabScaler;
  imbalance_strategy?: LabImbalanceStrategy;
  context_type?: LabContextType;
}

export interface LabRunPreprocessing {
  version: string;
  categorical_encoding: LabCategoricalEncoding;
  scaler: LabScaler;
  features: string[];
  encoded_categorical_features?: string[];
  fit_scope?: string;
}

export interface LabClassSnapshot {
  rows: number;
  positives: number;
  negatives: number;
  positive_rate: number;
  imbalance_ratio: number | null;
}

export interface LabRunImbalance {
  strategy: LabImbalanceStrategy;
  applied_to?: string;
  train_before: LabClassSnapshot;
  train_after: LabClassSnapshot;
  severity: "BALANCED" | "MODERATE" | "HIGH" | "EXTREME";
  severity_label: string;
  recommended_strategy: LabImbalanceStrategy;
  recommendation_reason: string;
  note: string;
}

export interface LabCurvePoint {
  threshold: number;
  tp: number;
  fp: number;
  fn: number;
  tn: number;
  flagged: number;
  precision: number | null;
  recall: number | null;
  f1: number;
  accuracy?: number | null;
  flagged_per_10k: number;
}

export interface LabRanking {
  average_precision: number | null;
  roc_auc: number | null;
}

export interface LabStability {
  delta_f1: number | null;
  delta_pr_auc: number | null;
  delta_accuracy: number | null;
  status: "STABLE" | "MODERATE_DRIFT" | "OVERFIT_RISK" | "INSUFFICIENT_DATA";
  label: string;
}

export interface LabTestResult extends LabCurvePoint {
  average_precision: number | null;
  roc_auc: number | null;
}

export interface LabModelResult {
  key: string;
  name: string;
  kind: LabModelKind;
  description: string;
  seconds: number;
  default_index: number;
  validation_ranking: LabRanking;
  validation_at_default?: LabCurvePoint;
  validation_curve: LabCurvePoint[];
  validation_by_category?: { category: string; positives: number; caught: number }[] | null;
  validation_category_curve?: { category: string; positives: number; caught: number }[][] | null;
  test_ranking?: LabRanking | null;
  test_at_default?: LabCurvePoint | null;
  test_at_threshold?: LabCurvePoint | null;
  test_curve?: LabCurvePoint[] | null;
  test_by_category?: { category: string; positives: number; caught: number }[] | null;
  test_category_curve?: { category: string; positives: number; caught: number }[][] | null;
  stability?: LabStability | null;
  top_features: { feature: string; share: number; direction: string | null; definition: string }[];
}

export interface LabSplitPart {
  rows: number;
  positives?: number;
  date_from: string | null;
  date_to: string | null;
}

export interface LabRunResults {
  context_type?: LabContextType;
  protocol: Record<string, unknown> & {
    train_share: number;
    validation_share?: number;
    test_share?: number;
    context_type?: LabContextType;
  };
  split: { train: LabSplitPart; validation: LabSplitPart; test: LabSplitPart };
  features: {
    requested_groups: string[];
    used: string[];
    unusable: string[];
    definitions: Record<string, string>;
    feature_seconds: number;
  };
  preprocessing?: LabRunPreprocessing | null;
  imbalance?: LabRunImbalance | null;
  models: LabModelResult[];
  positive_category_coverage?: {
    train?: Record<string, number>;
    validation?: Record<string, number>;
    test?: Record<string, number>;
  };
  best_model: string;
  seconds: number;
}

export interface LabRun {
  id: string;
  dataset_id: string;
  dataset_name: string;
  created_at: string;
  seconds: number;
  config: LabRunIn;
  results: LabRunResults;
  saved_versions: { model_key: string; version: string; threshold: number }[];
  evaluation: LabEvaluation;
  synthetic_notice: string;
}

export interface LabSavedModel {
  model_version_id: string;
  version: string;
  state: string;
  threshold: number;
  model_key: string;
  model_name: string;
  validation: LabCurvePoint;
  test: LabCurvePoint;
  accuracy?: number | null;
  validation_ranking?: LabRanking;
  test_ranking?: LabRanking;
  test_at_threshold?: LabCurvePoint;
  created_at: string;
  already_saved: boolean;
}

export type LabModelState = "DRAFT" | "IN_SIMULATION" | "PENDING_APPROVAL" | "ACTIVE" | "SUSPENDED" | "RETIRED";

export interface LabHistoryEntry {
  at: string;
  actor_email: string | null;
  actor_role: string | null;
  from_state: string | null;
  to_state: string;
  action: string | null;
  reason: string | null;
}

export interface LabModelVersion {
  id: string;
  version: string;
  unit?: LabContextType;
  context_type?: LabContextType;
  state: LabModelState;
  artefact_type: string;
  model_key: string | null;
  model_name: string;
  training_kind: string;
  threshold: number;
  dataset_id: string | null;
  dataset_name: string | null;
  lab_run_id: string | null;
  validation: Partial<LabCurvePoint>;
  test: Partial<LabCurvePoint>;
  accuracy?: number | null;
  validation_ranking?: LabRanking;
  test_ranking?: LabRanking;
  test_at_threshold?: Partial<LabCurvePoint>;
  preprocessing?: LabRunPreprocessing | null;
  imbalance?: LabRunImbalance | null;
  created_by_email: string | null;
  submitted_by_email: string | null;
  approved_by_email: string | null;
  approved_at: string | null;
  superseded_by_version: string | null;
  created_at: string;
  history: LabHistoryEntry[];
  evaluation_state?: "REVEALED" | "LEGACY_EXPOSED";
}

export interface LabModelAlertsState {
  rule_ref: string;
  version: number | null;
  state: string | null;
  active: boolean;
  reason_code: string | null;
  severity: string | null;
}

export interface LabModelsResponse {
  items: LabModelVersion[];
  model_alerts: LabModelAlertsState;
  min_reason_length: number;
  synthetic_notice: string;
  signal_notice: string;
}

export interface LabMonitorModelRun {
  model_version: string;
  unit: string;
  threshold: number;
  units_scored: number;
  units_flagged: number;
  scores_stored: number;
  observations_skipped_currency: number;
}

export interface LabMonitorResult {
  file_name: string;
  file_format: string;
  mapping_report: { notes: string[]; quarantine_reasons: { reason: string; rows: number }[] };
  batch_ref: string | null;
  batch_status: string | null;
  total_rows: number;
  accepted: number;
  quarantined: number;
  quarantine_preview: { row_number: number; error_reason: string }[];
  account_proxies_created: number;
  rule_alerts_created: number;
  models: LabMonitorModelRun[];
  model_alerts_created: number;
  model_alerts_active: boolean;
  seconds: number;
  signal_notice: string;
  synthetic_notice: string;
}
