// Screening, relationship graph and AI narrative (FRD D5, D6, D11).

export type ScreeningState = "POTENTIAL_MATCH" | "UNDER_REVIEW" | "POSSIBLE_MATCH" | "CONFIRMED_MATCH" | "DISMISSED_NO_MATCH";
export type DiscriminatingAttribute = "date_of_birth" | "country" | "name" | "other";

export interface WatchlistVersion { id: string; version: number; label: string | null; is_active: boolean; record_count: number; source_file_name: string; loaded_at: string; synthetic: boolean }
export interface ScreeningRun { id: string; list_version: number; algorithm_version: string; threshold: string; created_at: string; in_scope: number; screened: number; not_screenable: number; new_potential_matches: number }
export interface ScreeningParty { customer_id: string; customer_ref: string; full_name: string; date_of_birth: string | null; country: string | null }
export interface ScreeningSummary { id: string; state: ScreeningState; party: ScreeningParty; list_record_id: string; list_type: string; list_primary_name: string; list_version: number; combined_score: string; high_frequency_name_flag: boolean; created_at: string }
export interface ScreeningList { items: ScreeningSummary[]; total: number; limit: number; offset: number; notice: string; list_label: string }
export interface ScreeningCoverage {
  run: ScreeningRun | null; by_state: Record<ScreeningState, number>; open_potential_matches: number; notice: string; list_label: string;
  not_screenable_parties: { customer_id: string; customer_ref: string; full_name: string; reason: string }[];
}
export interface ScreeningDetail {
  id: string; correlation_id?: string; state: ScreeningState; party: ScreeningParty; list_version: number; algorithm_version: string; threshold_applied: string;
  combined_score: string; name_score: string; secondary_score: string | null; matched_attributes: string[]; differing_attributes: string[];
  high_frequency_name_flag: boolean; reviewer_email: string | null; escalated_by_email: string | null; decided_by_email: string | null; confirmed_by_email: string | null;
  review_rationale: string | null; discriminating_attribute: string | null; confirmation_evidence_id: string | null; decided_at: string | null; created_at: string;
  needs_case: boolean; notice: string; list_label: string;
  list_record: { list_record_id: string; list_type: string; primary_name: string; aliases: string[]; date_of_birth: string | null; nationality: string | null; country: string | null; position_or_role: string | null; note: string | null };
  prior_decisions: { result_id: string; state: ScreeningState; list_version: number; rationale: string | null; discriminating_attribute: string | null; decided_at: string | null }[];
  eligible_evidence: { id: string; case_number: string; file_name: string; description: string | null }[];
}

export interface GraphNode { key: string; node_type: "CUSTOMER" | "ACCOUNT" | "DEVICE" | "COUNTERPARTY"; label: string; depth: number; customer_id: string | null; customer_ref: string | null; component_size: number; attrs: Record<string, unknown> }
export interface GraphEdge { from_key: string; to_key: string; edge_type: "OWNS_ACCOUNT" | "USED_DEVICE" | "TRANSACTED_WITH"; first_seen: string | null; last_seen: string | null; occurrence_count: number; weight: string; specificity_flag: "SPECIFIC" | "LOW_SPECIFICITY"; attrs: Record<string, unknown> }
export interface GraphSignal { signal_code: string; value: number | string; description: string; parameters: Record<string, unknown> }
export interface GraphData {
  seed_key: string; nodes: GraphNode[]; edges: GraphEdge[]; truncated: boolean; depth_requested: number; depth_cap: number; node_cap: number;
  signals: GraphSignal[]; graph_version: number; graph_refreshed_at: string; stale: boolean; transactions_since_refresh: number; edge_types_built: string[]; interpretation_caption: string;
}
export interface GraphStatus { built: boolean; graph_version: number | null; graph_refreshed_at: string | null; node_count: number | null; edge_count: number | null; stale: boolean; transactions_since_refresh: number; depth_cap: number; node_cap: number; interpretation_caption: string }

export type NarrativeState = "UNDER_HUMAN_REVIEW" | "APPROVED_INTO_CASE" | "EDITED_AND_APPROVED" | "REJECTED_DISCARDED";
export interface NarrativeParagraph { text: string; citations: { type: string; id: string }[] }
export interface NarrativeSection { name: string; paragraphs: NarrativeParagraph[] }
export interface NarrativeFlag { id: string; section_index: number; paragraph_index: number; flag_type: string; extracted_value: string; state: "OPEN" | "ACCEPTED_PARAPHRASE" | "RESOLVED_BY_EDIT"; resolved_by_email: string | null; resolved_at: string | null }
export interface NarrativeSummary { id: string; state: NarrativeState; provider: "LLM" | "TEMPLATE"; banner: string | null; open_flag_count: number; requested_by_email: string; created_at: string }
export interface NarrativeDetail {
  id: string; case_id: string; state: NarrativeState; provider: "LLM" | "TEMPLATE"; model_id: string | null; banner: string | null; provider_label: string;
  sections: NarrativeSection[]; generated_sections: NarrativeSection[]; edited: boolean; flags: NarrativeFlag[]; open_flag_count: number;
  source_labels: Record<string, string>; package_hash: string; requested_by_email: string; decided_by_email: string | null; decision_rationale: string | null; created_at: string; decided_at: string | null;
}
export interface UsageLogEntry { id: string; event_type: string; actor_email: string; provider: string | null; model_id: string | null; outcome: string; fallback_used: boolean; fallback_reason: string | null; flags_raised: number; created_at: string }
