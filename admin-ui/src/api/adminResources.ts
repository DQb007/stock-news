import { apiRequest } from "./client";
import type {
  AdminUser,
  AuditLog,
  DeadLetter,
  EmailRecipient,
  NewsSource,
  PipelineTrace,
  WatchlistSymbol
} from "./types";

export interface ListParams {
  limit: number;
  offset: number;
  status?: string;
  taskName?: string;
  enabled?: string;
  group?: string;
  actorEmail?: string;
  action?: string;
  resourceType?: string;
}

function query(params: Record<string, string | number | undefined>) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") {
      search.set(key, String(value));
    }
  }
  return search.toString();
}

export function listPipelineTraces(params: ListParams) {
  return apiRequest<PipelineTrace[]>(
    `/admin/api/pipeline/traces?${query({
      limit: params.limit,
      offset: params.offset,
      status: params.status,
      task_name: params.taskName
    })}`
  );
}

export function getPipelineTrace(id: number) {
  return apiRequest<PipelineTrace>(`/admin/api/pipeline/traces/${id}`);
}

export function listDeadLetters(params: ListParams) {
  return apiRequest<DeadLetter[]>(
    `/admin/api/dead-letters?${query({
      limit: params.limit,
      offset: params.offset,
      status: params.status
    })}`
  );
}

export function getDeadLetter(id: number) {
  return apiRequest<DeadLetter>(`/admin/api/dead-letters/${id}`);
}

export function replayDeadLetter(id: number) {
  return apiRequest<Record<string, unknown>>(`/admin/api/dead-letters/${id}/replay`, {
    method: "POST"
  });
}

export function ignoreDeadLetter(id: number) {
  return apiRequest<Record<string, unknown>>(`/admin/api/dead-letters/${id}/ignore`, {
    method: "POST"
  });
}

export function listSymbols(params: ListParams) {
  return apiRequest<WatchlistSymbol[]>(
    `/admin/api/symbols?${query({ enabled: params.enabled ?? "all" })}`
  );
}

export function upsertSymbol(payload: Record<string, unknown>) {
  return apiRequest<WatchlistSymbol>("/admin/api/symbols", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function setSymbolEnabled(ticker: string, enabled: boolean) {
  return apiRequest<WatchlistSymbol>(`/admin/api/symbols/${encodeURIComponent(ticker)}/enabled`, {
    method: "PATCH",
    body: JSON.stringify({ enabled })
  });
}

export function deleteSymbol(ticker: string) {
  return apiRequest<{ deleted: boolean }>(`/admin/api/symbols/${encodeURIComponent(ticker)}`, {
    method: "DELETE"
  });
}

export function listSources(params: ListParams) {
  return apiRequest<NewsSource[]>(
    `/admin/api/sources?${query({ enabled: params.enabled ?? "all" })}`
  );
}

export function upsertSource(payload: Record<string, unknown>) {
  return apiRequest<NewsSource>("/admin/api/sources", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function setSourceEnabled(name: string, enabled: boolean) {
  return apiRequest<NewsSource>(`/admin/api/sources/${encodeURIComponent(name)}/enabled`, {
    method: "PATCH",
    body: JSON.stringify({ enabled })
  });
}

export function deleteSource(name: string) {
  return apiRequest<{ deleted: boolean }>(`/admin/api/sources/${encodeURIComponent(name)}`, {
    method: "DELETE"
  });
}

export function listRecipients(params: ListParams) {
  return apiRequest<EmailRecipient[]>(
    `/admin/api/recipients?${query({
      enabled: params.enabled ?? "all",
      group: params.group
    })}`
  );
}

export function upsertRecipient(payload: Record<string, unknown>) {
  return apiRequest<EmailRecipient>("/admin/api/recipients", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function setRecipientEnabled(email: string, enabled: boolean) {
  return apiRequest<EmailRecipient>(
    `/admin/api/recipients/${encodeURIComponent(email)}/enabled`,
    {
      method: "PATCH",
      body: JSON.stringify({ enabled })
    }
  );
}

export function deleteRecipient(email: string) {
  return apiRequest<{ deleted: boolean }>(`/admin/api/recipients/${encodeURIComponent(email)}`, {
    method: "DELETE"
  });
}

export function listAdminUsers() {
  return apiRequest<AdminUser[]>("/admin/api/admin-users");
}

export function createAdminUser(payload: Record<string, unknown>) {
  return apiRequest<AdminUser>("/admin/api/admin-users", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function setAdminUserEnabled(email: string, enabled: boolean) {
  return apiRequest<AdminUser>(
    `/admin/api/admin-users/${encodeURIComponent(email)}/enabled`,
    {
      method: "PATCH",
      body: JSON.stringify({ enabled })
    }
  );
}

export function setAdminUserRole(email: string, role: string) {
  return apiRequest<AdminUser>(`/admin/api/admin-users/${encodeURIComponent(email)}/role`, {
    method: "PATCH",
    body: JSON.stringify({ role })
  });
}

export function resetAdminUserPassword(email: string, password: string) {
  return apiRequest<AdminUser>(
    `/admin/api/admin-users/${encodeURIComponent(email)}/reset-password`,
    {
      method: "POST",
      body: JSON.stringify({ password })
    }
  );
}

export function listAuditLogs(params: ListParams) {
  return apiRequest<AuditLog[]>(
    `/admin/api/audit-logs?${query({
      limit: params.limit,
      offset: params.offset,
      actor_email: params.actorEmail,
      action: params.action,
      resource_type: params.resourceType,
      status: params.status
    })}`
  );
}

export function getAuditLog(id: number) {
  return apiRequest<AuditLog>(`/admin/api/audit-logs/${id}`);
}
