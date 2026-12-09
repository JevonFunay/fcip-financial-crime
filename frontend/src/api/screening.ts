import type { ScreeningCoverage, ScreeningDetail, ScreeningList, ScreeningRun, ScreeningState, WatchlistVersion, DiscriminatingAttribute } from "../types/investigate";
import { apiClient } from "./client";

export async function fetchScreeningResults(params: { state?: ScreeningState; open_only?: boolean; customer_id?: string; limit?: number; offset?: number }): Promise<ScreeningList> {
  const { data } = await apiClient.get<ScreeningList>("/screening/results", { params });
  return data;
}
export async function fetchScreeningResult(id: string): Promise<ScreeningDetail> {
  const { data } = await apiClient.get<ScreeningDetail>(`/screening/results/${id}`);
  return data;
}
export async function fetchCoverage(): Promise<ScreeningCoverage> {
  const { data } = await apiClient.get<ScreeningCoverage>("/screening/coverage");
  return data;
}
export async function fetchWatchlists(): Promise<WatchlistVersion[]> {
  const { data } = await apiClient.get<WatchlistVersion[]>("/screening/watchlists");
  return data;
}
export async function loadSampleWatchlist(): Promise<WatchlistVersion> {
  const { data } = await apiClient.post<WatchlistVersion>("/screening/watchlists/sample");
  return data;
}
export async function uploadWatchlist(file: File, label: string, syntheticDeclaration = true): Promise<WatchlistVersion> {
  const body = new FormData();
  body.append("file", file);
  body.append("synthetic_declaration", syntheticDeclaration ? "true" : "false");
  if (label.trim()) body.append("label", label.trim());
  const { data } = await apiClient.post<WatchlistVersion>("/screening/watchlists", body);
  return data;
}
export async function startScreeningRun(): Promise<ScreeningRun> {
  const { data } = await apiClient.post<ScreeningRun>("/screening/runs");
  return data;
}
export const openResult = async (id: string) => (await apiClient.post<ScreeningDetail>(`/screening/results/${id}/open`)).data;
export const dismissResult = async (id: string, discriminating_attribute: DiscriminatingAttribute, rationale: string) =>
  (await apiClient.post<ScreeningDetail>(`/screening/results/${id}/dismiss`, { discriminating_attribute, rationale })).data;
export const escalateResult = async (id: string, rationale: string) => (await apiClient.post<ScreeningDetail>(`/screening/results/${id}/escalate`, { rationale })).data;
export const confirmResult = async (id: string, rationale: string, evidence_id: string) =>
  (await apiClient.post<ScreeningDetail>(`/screening/results/${id}/confirm`, { rationale, evidence_id })).data;
