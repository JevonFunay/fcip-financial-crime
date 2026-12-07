import type { Entity360, EntitySearchItem } from "../types";
import { apiClient } from "./client";

export async function searchEntities(search: string): Promise<{ items: EntitySearchItem[]; total: number }> {
  const { data } = await apiClient.get("/entities", { params: { search, limit: 25 } });
  return data;
}

export async function fetchEntity(id: string): Promise<Entity360> {
  const { data } = await apiClient.get<Entity360>(`/entities/${id}`);
  return data;
}
