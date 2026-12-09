import type { EvidenceItem } from "../types";
import type { GraphData, GraphStatus } from "../types/investigate";
import { apiClient } from "./client";

export async function fetchGraphStatus(): Promise<GraphStatus> {
  const { data } = await apiClient.get<GraphStatus>("/graph/status");
  return data;
}
export async function refreshGraph(): Promise<GraphStatus> {
  const { data } = await apiClient.post<GraphStatus>("/graph/refresh");
  return data;
}
export async function fetchEntityGraph(customerId: string, depth: number, maxNodes: number): Promise<GraphData> {
  const { data } = await apiClient.get<GraphData>(`/entities/${customerId}/graph`, { params: { depth, max_nodes: maxNodes } });
  return data;
}
export async function captureGraph(caseId: string, customerId: string, depth: number, maxNodes: number): Promise<EvidenceItem> {
  const { data } = await apiClient.post<EvidenceItem>("/graph/capture", { case_id: caseId, customer_id: customerId, depth, max_nodes: maxNodes });
  return data;
}
