import { apiRequest } from "./client";
import type {
  AIAssessment,
  CandidateEvent,
  EmailDelivery,
  PushDecision,
  RecentFailures
} from "./types";

export interface ListParams {
  limit: number;
  offset: number;
  eventType?: string;
  status?: string;
  shouldPush?: string;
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

export function listCandidates(params: ListParams) {
  return apiRequest<CandidateEvent[]>(
    `/admin/api/candidates?${query({
      limit: params.limit,
      offset: params.offset,
      event_type: params.eventType
    })}`
  );
}

export function getCandidate(id: number) {
  return apiRequest<CandidateEvent>(`/admin/api/candidates/${id}`);
}

export function listAiAssessments(params: ListParams) {
  return apiRequest<AIAssessment[]>(
    `/admin/api/ai-assessments?${query({
      limit: params.limit,
      offset: params.offset,
      event_type: params.eventType
    })}`
  );
}

export function getAiAssessment(id: number) {
  return apiRequest<AIAssessment>(`/admin/api/ai-assessments/${id}`);
}

export function listPushDecisions(params: ListParams) {
  return apiRequest<PushDecision[]>(
    `/admin/api/push-decisions?${query({
      limit: params.limit,
      offset: params.offset,
      should_push: params.shouldPush
    })}`
  );
}

export function getPushDecision(id: number) {
  return apiRequest<PushDecision>(`/admin/api/push-decisions/${id}`);
}

export function listEmailDeliveries(params: ListParams) {
  return apiRequest<EmailDelivery[]>(
    `/admin/api/email-deliveries?${query({
      limit: params.limit,
      offset: params.offset,
      status: params.status
    })}`
  );
}

export function getEmailDelivery(id: number) {
  return apiRequest<EmailDelivery>(`/admin/api/email-deliveries/${id}`);
}

export function retryEmailDelivery(id: number) {
  return apiRequest<Record<string, unknown>>(`/admin/api/email-deliveries/${id}/retry`, {
    method: "POST"
  });
}

export function getRecentFailures(limit = 10) {
  return apiRequest<RecentFailures>(`/admin/api/dashboard/recent-failures?limit=${limit}`);
}
