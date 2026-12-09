import type { NarrativeDetail, NarrativeSection, NarrativeSummary, UsageLogEntry } from "../types/investigate";
import { apiClient } from "./client";

export async function fetchNarratives(caseId: string): Promise<NarrativeSummary[]> {
  const { data } = await apiClient.get<NarrativeSummary[]>(`/cases/${caseId}/narratives`);
  return data;
}
export async function fetchNarrative(id: string): Promise<NarrativeDetail> {
  const { data } = await apiClient.get<NarrativeDetail>(`/narratives/${id}`);
  return data;
}
export async function requestNarrative(caseId: string): Promise<NarrativeDetail> {
  const { data } = await apiClient.post<NarrativeDetail>(`/cases/${caseId}/narrative`);
  return data;
}
export const editNarrative = async (id: string, sections: NarrativeSection[]) => (await apiClient.put<NarrativeDetail>(`/narratives/${id}/edit`, { sections })).data;
export const resolveFlag = async (id: string, flagId: string) => (await apiClient.post<NarrativeDetail>(`/narratives/${id}/flags/${flagId}/resolve`)).data;
export const approveNarrative = async (id: string, rationale?: string) =>
  (await apiClient.post<NarrativeDetail>(`/narratives/${id}/approve`, rationale?.trim() ? { rationale: rationale.trim() } : {})).data;
export const rejectNarrative = async (id: string, rationale: string) => (await apiClient.post<NarrativeDetail>(`/narratives/${id}/reject`, { rationale })).data;
export async function fetchUsageLog(caseId: string): Promise<{ items: UsageLogEntry[]; total: number }> {
  const { data } = await apiClient.get("/ai-usage-log", { params: { case_id: caseId } });
  return data;
}
