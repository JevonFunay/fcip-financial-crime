import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import RuleState


class LabFieldSpec(BaseModel):
    key: str
    label: str
    required: bool
    help: str


class LabFeatureGroup(BaseModel):
    key: str
    label: str
    description: str
    default: bool
    features: list[str]


class LabModelSpec(BaseModel):
    key: str
    name: str
    kind: Literal["supervised", "unsupervised"]
    description: str
    default: bool


class LabOptionSpec(BaseModel):
    key: str
    label: str
    description: str
    default: bool


class LabContextSpec(BaseModel):
    key: Literal["FRAUD", "AML"]
    label: str
    unit_label: str
    summary: str
    focus_typologies: list[str]
    default: bool


class LabOptions(BaseModel):
    fields: list[LabFieldSpec]
    feature_groups: list[LabFeatureGroup]
    feature_groups_by_context: dict[str, list[LabFeatureGroup]] = Field(default_factory=dict)
    context_types: list[LabContextSpec] = []
    models: list[LabModelSpec]
    categorical_encodings: list[LabOptionSpec] = []
    scalers: list[LabOptionSpec] = []
    imbalance_strategies: list[LabOptionSpec] = []
    max_upload_bytes: int
    min_per_class: int
    synthetic_notice: str


class LabSuggestion(BaseModel):
    fields: dict[str, str]
    label_column: str | None
    positive_values: list[str]
    negative_values: list[str] = []
    category_column: str | None
    date_format: Literal["iso", "month_first"]
    default_currency: str | None = None
    low_cardinality: dict[str, list[str]]


class SourceFileMeta(BaseModel):
    table_name: str
    file_name: str
    file_format: str
    file_sha256: str
    file_size_bytes: int
    row_count: int
    columns: list[str]
    role_guess: str = "reference"
    storage_relpath: str | None = None


class JoinStepIn(BaseModel):
    left_table: str = Field(min_length=1)
    right_table: str = Field(min_length=1)
    left_key: str = Field(min_length=1)
    right_key: str = Field(min_length=1)
    join_type: Literal["left", "inner"] = "left"
    is_label_table: bool = False
    reason: str | None = None


class JoinStep(JoinStepIn):
    estimated_cardinality: str | None = None
    key_overlap: float | None = None
    left_coverage: float | None = None
    rows_before: int | None = None
    rows_after: int | None = None
    matched_rows: int | None = None
    match_rate: float | None = None
    added_columns: list[str] = Field(default_factory=list)
    renamed_columns: dict[str, str] = Field(default_factory=dict)
    explosion_prevented: bool = False
    right_duplicates_removed: int = 0
    warning: str | None = None


class LabJoinPlan(BaseModel):
    base_table: str
    union_tables: list[str] = Field(default_factory=list)
    steps: list[JoinStep] = Field(default_factory=list)
    unjoined_tables: list[str] = Field(default_factory=list)
    source: str = "heuristic"
    warnings: list[str] = Field(default_factory=list)
    result_rows: int | None = None
    result_columns: int | None = None
    sql_engine: str | None = None
    custom_sql_mode: bool = False
    join_sql: str | None = None
    inference_sql: str | None = None
    revision: int = 1


class LabJoinPlanIn(BaseModel):
    base_table: str | None = None
    union_tables: list[str] | None = None
    steps: list[JoinStepIn] | None = None
    custom_sql: str | None = None
    inference_sql: str | None = None
    source: Literal["manual", "manual_sql", "heuristic", "llm"] = "manual"


class LabMappingIn(BaseModel):
    fields: dict[str, str | None]
    label_column: str = Field(min_length=1)
    positive_values: list[str] = Field(min_length=1)
    negative_values: list[str] | None = Field(None, min_length=1)
    category_column: str | None = None
    date_format: Literal["iso", "month_first"] = "iso"
    default_currency: str | None = Field(None, max_length=3)


class LabRunSummary(BaseModel):
    id: uuid.UUID
    created_at: datetime
    seconds: float
    best_model: str | None
    models: list[str]


class LabDatasetOut(BaseModel):
    id: uuid.UUID
    name: str
    file_name: str
    file_sha256: str
    file_size_bytes: int
    file_format: str
    row_count: int
    columns: list[str]
    preview: list[dict]
    suggestion: LabSuggestion
    mapping: dict | None
    validation: dict | None
    status: str
    context_type: str = "FRAUD"
    cleansing_config: dict | None = None
    source_files_meta: list[SourceFileMeta] | None = None
    join_plan: LabJoinPlan | None = None
    join_sql: str | None = None
    inference_sql: str | None = None
    has_eda: bool = False
    feature_recommendations: dict = Field(default_factory=dict)
    uploaded_by_email: str | None
    created_at: datetime
    runs: list[LabRunSummary] = []
    evaluation: dict = {}
    imbalance: dict | None = None


class LabJoinPlanOut(BaseModel):
    dataset: LabDatasetOut
    join_report: dict


class LabLlmSuggestOut(BaseModel):
    dataset_id: uuid.UUID
    source: Literal["llm", "heuristic"]
    model_id: str | None = None
    fallback_reason: str | None = None
    summary: str
    mapping: LabSuggestion
    join_plan: dict | None = None
    join_sql: str | None = None
    inference_sql: str | None = None
    field_reasons: dict[str, str] = Field(default_factory=dict)
    sample_rows_sent: int = 0


class LabCleansingConfigIn(BaseModel):
    drop_duplicates: bool = False
    duplicate_subset: list[str] | None = None
    column_actions: dict[str, Literal["none", "median", "mean", "mode", "UNKNOWN", "drop_rows"]] = Field(
        default_factory=dict
    )
    context_type: Literal["FRAUD", "AML"] | None = None


class LabEdaOut(BaseModel):
    dataset_id: uuid.UUID
    dataset_name: str
    context_type: str
    cleansing_config: dict | None = None
    eda: dict


class LabCleansingOut(BaseModel):
    dataset: LabDatasetOut
    cleansing_report: dict
    eda: dict


class LabRunIn(BaseModel):
    feature_groups: list[str] = Field(min_length=1)
    models: list[str] = Field(min_length=1)
    train_share: float = Field(0.7, ge=0.5, le=0.8)
    categorical_encoding: Literal["frequency", "one_hot"] = "frequency"
    scaler: Literal["standard", "robust", "minmax", "none"] = "standard"
    imbalance_strategy: Literal["none", "class_weight", "smote", "undersampling"] = "class_weight"
    context_type: Literal["FRAUD", "AML"] = "FRAUD"


class LabCurvePointOut(BaseModel):
    threshold: float
    tp: int
    fp: int
    fn: int
    tn: int
    flagged: int
    precision: float | None = None
    recall: float | None = None
    f1: float
    accuracy: float | None = None
    flagged_per_10k: float


class LabRankingOut(BaseModel):
    average_precision: float | None = None
    roc_auc: float | None = None


class LabStabilityOut(BaseModel):
    delta_f1: float | None = None
    delta_pr_auc: float | None = None
    delta_accuracy: float | None = None
    status: Literal["STABLE", "MODERATE_DRIFT", "OVERFIT_RISK", "INSUFFICIENT_DATA"]
    label: str


class LabSavedVersion(BaseModel):
    model_key: str
    version: str
    threshold: float


class LabRunOut(BaseModel):
    id: uuid.UUID
    dataset_id: uuid.UUID
    dataset_name: str
    created_at: datetime
    seconds: float
    config: dict
    results: dict
    saved_versions: list[LabSavedVersion]
    synthetic_notice: str
    evaluation: dict = {}


class LabSaveIn(BaseModel):
    model_key: str
    threshold_index: int = Field(ge=0)


class LabSavedModelOut(BaseModel):
    model_version_id: uuid.UUID
    version: str
    state: RuleState
    threshold: float
    model_key: str
    model_name: str
    validation: dict
    test: dict
    accuracy: float | None = None
    validation_ranking: dict = Field(default_factory=dict)
    test_ranking: dict = Field(default_factory=dict)
    test_at_threshold: dict = Field(default_factory=dict)
    created_at: datetime
    already_saved: bool


class LabHistoryEntry(BaseModel):
    at: datetime
    actor_email: str | None
    actor_role: str | None
    from_state: str | None
    to_state: str
    action: str | None
    reason: str | None


class LabModelVersionOut(BaseModel):
    evaluation_state: str = "LEGACY_EXPOSED"
    id: uuid.UUID
    version: str
    unit: str = "FRAUD"
    context_type: str = "FRAUD"
    state: RuleState
    artefact_type: str
    model_key: str | None
    model_name: str
    training_kind: str
    threshold: float
    dataset_id: uuid.UUID | None
    dataset_name: str | None
    lab_run_id: uuid.UUID | None
    validation: dict
    test: dict
    accuracy: float | None = None
    validation_ranking: dict = Field(default_factory=dict)
    test_ranking: dict = Field(default_factory=dict)
    test_at_threshold: dict = Field(default_factory=dict)
    preprocessing: dict | None = None
    imbalance: dict | None = None
    created_by_email: str | None
    submitted_by_email: str | None
    approved_by_email: str | None
    approved_at: datetime | None
    superseded_by_version: str | None
    created_at: datetime
    history: list[LabHistoryEntry]


class LabModelAlertsState(BaseModel):
    rule_ref: str
    version: int | None
    state: str | None
    active: bool
    reason_code: str | None
    severity: str | None


class LabModelsOut(BaseModel):
    items: list[LabModelVersionOut]
    model_alerts: LabModelAlertsState
    min_reason_length: int
    synthetic_notice: str
    signal_notice: str


class LabSubmitIn(BaseModel):
    justification: str = Field(min_length=1, max_length=2000)


class LabApproveIn(BaseModel):
    note: str = Field(min_length=1, max_length=2000)
    # None leaves the ML_SCORE switch as it is; True/False switches it with this approval.
    model_alerts: bool | None = None


class LabReasonIn(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


class LabModelAlertsIn(BaseModel):
    enabled: bool
    reason: str = Field(min_length=1, max_length=2000)


class LabMonitorModelRun(BaseModel):
    model_version: str
    unit: str
    threshold: float
    units_scored: int
    units_flagged: int
    scores_stored: int
    observations_skipped_currency: int = 0


class LabMonitorOut(BaseModel):
    file_name: str
    file_format: str
    mapping_report: dict
    batch_ref: str | None
    batch_status: str | None
    total_rows: int
    accepted: int
    quarantined: int
    quarantine_preview: list[dict]
    account_proxies_created: int
    rule_alerts_created: int
    models: list[LabMonitorModelRun]
    model_alerts_created: int
    model_alerts_active: bool
    seconds: float
    signal_notice: str
    synthetic_notice: str
