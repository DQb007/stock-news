import { ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, AlertTriangle, CheckCircle2, ClipboardList, Layers3, MailWarning, Play } from "lucide-react";
import { apiRequest } from "../api/client";
import { getDashboardSummary } from "../api/dashboard";
import { getRecentFailures } from "../api/eventFlow";
import { RoleGate } from "../components/RoleGate";
import { StatusBadge } from "../components/StatusBadge";

export function DashboardPage() {
  const queryClient = useQueryClient();
  const summary = useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: getDashboardSummary
  });
  const failures = useQuery({
    queryKey: ["dashboard", "recent-failures"],
    queryFn: () => getRecentFailures(6)
  });
  const runScheduler = useMutation({
    mutationFn: () =>
      apiRequest<{ jobs: Array<Record<string, unknown>> }>("/admin/api/scheduler/run-once", {
        method: "POST",
        body: JSON.stringify({ company_ir_limit: 20, sec_limit: 5 })
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["dashboard", "summary"] })
  });

  if (summary.isLoading) {
    return <div className="empty-state">正在加载控制台数据</div>;
  }
  if (summary.isError) {
    return <div className="error-state">控制台数据加载失败，请检查登录状态或后端服务。</div>;
  }

  const data = summary.data ?? {};
  const failedEmails =
    data.email_statuses?.find((item) => item.status === "failed")?.count ?? 0;
  const openDeadLetters =
    data.dead_letters?.statuses?.find((item) => item.status === "open")?.count ?? 0;
  const queueTotal = data.queues?.reduce((sum, item) => sum + item.count, 0) ?? 0;

  return (
    <div className="dashboard-grid">
      <section className="page-heading">
        <div>
          <span className="eyebrow">Live Triage</span>
          <h2>运维总览</h2>
          <p>优先关注失败邮件、死信任务、队列积压和最近失败链路。</p>
        </div>
        <RoleGate permission="scheduler:run">
          <button
            className="primary-button compact"
            type="button"
            onClick={() => runScheduler.mutate()}
            disabled={runScheduler.isPending}
          >
            <Play size={16} />
            {runScheduler.isPending ? "正在触发" : "手动运行调度"}
          </button>
        </RoleGate>
      </section>

      <div className="metric-grid">
        <Metric label="待处理死信" value={openDeadLetters} tone="danger" icon={<AlertTriangle size={21} />} />
        <Metric label="失败邮件" value={failedEmails} tone="danger" icon={<MailWarning size={21} />} />
        <Metric label="批准推送" value={data.push_decisions?.approved ?? 0} icon={<CheckCircle2 size={21} />} />
        <Metric label="候选事件" value={data.candidate_events ?? 0} icon={<ClipboardList size={21} />} />
        <Metric
          label="队列积压"
          value={queueTotal}
          tone={queueTotal > 0 ? "warning" : "normal"}
          icon={queueTotal > 0 ? <Layers3 size={21} /> : <Activity size={21} />}
        />
      </div>

      <section className="panel span-2">
        <div className="panel-header">
          <h3>队列状态</h3>
        </div>
        <div className="queue-list">
          {(data.queues ?? []).map((queue) => (
            <div className="queue-row" key={queue.queue}>
              <span>{queue.queue}</span>
              <strong>{queue.count}</strong>
            </div>
          ))}
        </div>
      </section>

      <section className="panel">
        <div className="panel-header">
          <h3>流水线状态</h3>
        </div>
        <div className="status-list">
          {(data.pipeline_traces?.statuses ?? []).map((item) => (
            <div className="status-row" key={item.status}>
              <StatusBadge value={item.status} />
              <strong>{item.count}</strong>
            </div>
          ))}
        </div>
      </section>

      <section className="panel span-all">
        <div className="panel-header">
          <h3>最近失败</h3>
          <StatusBadge value={failures.isError ? "failed" : failures.isLoading ? "running" : "succeeded"} />
        </div>
        <div className="failure-grid">
          <FailureColumn
            title="Pipeline Trace"
            rows={failures.data?.pipeline_traces ?? []}
            primaryKey="task_name"
            secondaryKey="error_message"
          />
          <FailureColumn
            title="Dead Letter"
            rows={failures.data?.dead_letters ?? []}
            primaryKey="failed_queue"
            secondaryKey="exc_message"
          />
          <FailureColumn
            title="Email"
            rows={failures.data?.email_deliveries ?? []}
            primaryKey="subject"
            secondaryKey="failure_reason"
          />
        </div>
      </section>
    </div>
  );
}

function Metric({
  label,
  value,
  icon,
  tone = "normal"
}: {
  label: string;
  value: number;
  icon: ReactNode;
  tone?: "normal" | "warning" | "danger";
}) {
  return (
    <div className={`metric-card metric-card--${tone}`}>
      <div className="metric-icon">{icon}</div>
      <div>
        <span>{label}</span>
        <strong>{value}</strong>
      </div>
    </div>
  );
}

function FailureColumn({
  title,
  rows,
  primaryKey,
  secondaryKey
}: {
  title: string;
  rows: Array<Record<string, unknown>>;
  primaryKey: string;
  secondaryKey: string;
}) {
  return (
    <div className="failure-column">
      <h4>{title}</h4>
      {rows.length === 0 ? (
        <div className="mini-empty">暂无失败</div>
      ) : (
        rows.slice(0, 4).map((row) => (
          <div className="failure-item" key={String(row.id)}>
            <strong>{String(row[primaryKey] ?? `#${row.id}`)}</strong>
            <span>{String(row[secondaryKey] ?? "无错误信息").slice(0, 120)}</span>
          </div>
        ))
      )}
    </div>
  );
}
