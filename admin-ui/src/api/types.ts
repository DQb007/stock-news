export type Permission =
  | "read"
  | "email:retry"
  | "dead_letter:replay"
  | "dead_letter:ignore"
  | "scheduler:run"
  | "source:set_enabled"
  | "config:write"
  | "admin_users:write";

export type AdminRole = "viewer" | "operator" | "admin";

export interface CurrentAdminUser {
  id: number;
  email: string;
  role: AdminRole;
  permissions: Permission[];
}

export interface DashboardSummary {
  queues?: Array<{ queue: string; count: number }>;
  raw_items?: number;
  candidate_events?: number;
  ai_assessments?: number;
  push_decisions?: {
    total: number;
    approved: number;
  };
  email_statuses?: Array<{ status: string; count: number }>;
  pipeline_traces?: {
    total: number;
    statuses: Array<{ status: string; count: number }>;
    recent_failures: Array<Record<string, unknown>>;
  };
  dead_letters?: {
    total: number;
    statuses: Array<{ status: string; count: number }>;
    recent_open: Array<Record<string, unknown>>;
  };
}

export type ApiRecord = Record<string, unknown> & { id: number };

export interface CandidateEvent extends ApiRecord {
  normalized_event_id: number;
  event_type: string;
  rule_id: string;
  rule_score: number;
  evidence_json: unknown;
  created_at: string | null;
}

export interface AIAssessment extends ApiRecord {
  candidate_event_id: number;
  bullish_score: number;
  confidence_score: number;
  event_type: string;
  event_type_label?: string;
  impact_horizon: string;
  impact_horizon_label?: string;
  risk_flags_json: unknown;
  risk_flags_labels?: string[];
  cn_title: string;
  cn_summary: string;
  cn_bullish_reason: string;
  cn_risk_note: string;
  evidence_summary: string;
  model_version: string;
  prompt_version: string;
  created_at: string | null;
}

export interface PushDecision extends ApiRecord {
  ai_assessment_id: number;
  ticker?: string;
  event_type?: string;
  should_push: boolean;
  decision_reason: string;
  threshold_snapshot_json: unknown;
  decided_at: string | null;
}

export interface EmailDelivery extends ApiRecord {
  push_decision_id: number;
  recipient_group: string;
  recipient_snapshot: unknown;
  subject: string;
  status: string;
  failure_reason: string | null;
  retry_count: number;
  sent_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface RecentFailures {
  pipeline_traces: ApiRecord[];
  dead_letters: ApiRecord[];
  email_deliveries: EmailDelivery[];
}

export interface WatchlistSymbol extends ApiRecord {
  ticker: string;
  company_name: string;
  aliases: string[];
  sector: string | null;
  enabled: boolean;
  priority_weight: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface NewsSource extends ApiRecord {
  name: string;
  source_type: string;
  trust_level: number;
  fetch_interval_seconds: number;
  enabled: boolean;
  config_json: unknown;
  created_at: string | null;
  updated_at: string | null;
}

export interface EmailRecipient extends ApiRecord {
  email: string;
  name: string | null;
  recipient_group: string;
  enabled: boolean;
  notes: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface AdminUser extends ApiRecord {
  email: string;
  role: AdminRole;
  enabled: boolean;
  last_login_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface PipelineTrace extends ApiRecord {
  trace_key: string;
  job_id: string | null;
  queue_name: string | null;
  task_name: string;
  status: string;
  entity_type: string | null;
  entity_id: number | null;
  payload_json: unknown;
  result_json: unknown;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface DeadLetter extends ApiRecord {
  failed_job_id: string;
  failed_queue: string;
  task_name: string | null;
  status: string;
  exc_type: string | null;
  exc_message: string | null;
  payload_json: unknown;
  replayed_job_id: string | null;
  replayed_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface AuditLog extends ApiRecord {
  actor_user_id: number | null;
  actor_email: string | null;
  actor_role: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  method: string | null;
  path: string | null;
  request_ip: string | null;
  status: string;
  before_json: unknown;
  after_json: unknown;
  error_message: string | null;
  created_at: string | null;
}
