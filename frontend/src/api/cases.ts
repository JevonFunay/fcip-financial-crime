import type { CaseDetail, CaseListResponse, CaseReportDraft, CaseStatus, EvidenceItem, EvidenceListResponse } from "../types";
import { apiClient } from "./client";

export async function createCase(alertId: string): Promise<CaseDetail> {
  const { data } = await apiClient.post<CaseDetail>("/cases", { alert_id: alertId });
  return data;
}

export async function fetchCase(id: string): Promise<CaseDetail> {
  const { data } = await apiClient.get<CaseDetail>(`/cases/${id}`);
  return data;
}

export async function fetchCases(
  status?: CaseStatus,
  page?: { limit: number; offset: number },
): Promise<CaseListResponse> {
  const { data } = await apiClient.get<CaseListResponse>("/cases", { params: { status, limit: 50, ...page } });
  return data;
}

export async function startCase(id: string): Promise<CaseDetail> {
  const { data } = await apiClient.post<CaseDetail>(`/cases/${id}/start`);
  return data;
}

export async function submitClosure(id: string, reason: string): Promise<CaseDetail> {
  const { data } = await apiClient.post<CaseDetail>(`/cases/${id}/submit-closure`, { reason });
  return data;
}

export async function approveClosure(id: string): Promise<CaseDetail> {
  const { data } = await apiClient.post<CaseDetail>(`/cases/${id}/approve-closure`);
  return data;
}

export async function rejectClosure(id: string, reason: string): Promise<CaseDetail> {
  const { data } = await apiClient.post<CaseDetail>(`/cases/${id}/reject-closure`, { reason });
  return data;
}

export async function fetchEvidence(caseId: string): Promise<EvidenceListResponse> {
  const { data } = await apiClient.get<EvidenceListResponse>(`/cases/${caseId}/evidence`);
  return data;
}

// A note is stored as NOTE evidence: the text is the file content (hashed) and the description.
export async function addNote(caseId: string, text: string): Promise<EvidenceItem> {
  const form = new FormData();
  form.append("file", new Blob([text], { type: "text/plain" }), "catatan.txt");
  const { data } = await apiClient.post<EvidenceItem>(`/cases/${caseId}/evidence`, form, {
    params: { evidence_type: "NOTE", description: text },
  });
  return data;
}

export async function uploadEvidenceFile(
  caseId: string,
  file: File,
  evidenceType: "DOCUMENT" | "SCREENSHOT" | "OTHER",
  description: string,
): Promise<EvidenceItem> {
  const form = new FormData();
  form.append("file", file, file.name);
  const { data } = await apiClient.post<EvidenceItem>(`/cases/${caseId}/evidence`, form, {
    params: { evidence_type: evidenceType, description: description.trim() || file.name },
  });
  return data;
}

export async function fetchReportDraft(caseId: string): Promise<CaseReportDraft> {
  const { data } = await apiClient.get<CaseReportDraft>(`/cases/${caseId}/report-draft`);
  return data;
}
