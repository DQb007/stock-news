import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ReactNode, useMemo, useState } from "react";
import { RotateCcw } from "lucide-react";
import type {
  AIAssessment,
  ApiRecord,
  CandidateEvent,
  EmailDelivery,
  PushDecision
} from "../../api/types";
import {
  getAiAssessment,
  getCandidate,
  getEmailDelivery,
  getPushDecision,
  listAiAssessments,
  listCandidates,
  listEmailDeliveries,
  listPushDecisions,
  retryEmailDelivery
} from "../../api/eventFlow";
import { Column, DataTable } from "../../components/DataTable";
import { DetailDrawer, DetailGrid } from "../../components/DetailDrawer";
import { FilterBar, FilterOption, PaginationBar } from "../../components/FilterBar";
import { JsonBlock } from "../../components/JsonBlock";
import { RoleGate } from "../../components/RoleGate";
import { StatusBadge } from "../../components/StatusBadge";

type EventFlowKind = "candidates" | "ai" | "decisions" | "emails";
type EventFlowConfig = {
  title: string;
  description: string;
  filterLabel: string;
  filterOptions: FilterOption[];
  list: (params: Parameters<typeof listCandidates>[0]) => Promise<ApiRecord[]>;
  detail: (id: number) => Promise<ApiRecord>;
  detailTitle: (row?: ApiRecord | null) => string;
  columns: Column<ApiRecord>[];
};

const DEFAULT_PAGE_LIMIT = 20;

const EVENT_TYPE_OPTIONS: FilterOption[] = [
  { label: "全部类型", value: "" },
  { label: "纳斯达克100指数纳入", value: "NASDAQ100_INDEX_INCLUSION" },
  { label: "FDA/临床/监管重大成功", value: "FDA_APPROVAL_OR_BREAKTHROUGH" },
  { label: "财报超预期并上调指引", value: "EARNINGS_BEAT_AND_RAISE" },
  { label: "重大合同或关键客户", value: "MAJOR_CONTRACT_OR_CUSTOMER" },
  { label: "并购或高溢价收购", value: "ACQUISITION_OR_BUYOUT_PREMIUM" },
  { label: "大额回购或特别股息", value: "LARGE_BUYBACK_OR_DIVIDEND" },
  { label: "战略合作", value: "STRATEGIC_PARTNERSHIP" },
  { label: "法律或监管胜利", value: "LEGAL_OR_REGULATORY_WIN" },
  { label: "纳斯达克上市或升板", value: "NASDAQ_UPLISTING_OR_LISTING" }
];

const EVENT_TYPE_LABELS: Record<string, string> = Object.fromEntries(
  EVENT_TYPE_OPTIONS.filter((option) => option.value).map((option) => [option.value, option.label])
);

const IMPACT_HORIZON_LABELS: Record<string, string> = {
  short_term: "短期",
  medium_term: "中期",
  long_term: "长期"
};

const BOOLEAN_OPTIONS: FilterOption[] = [
  { label: "全部", value: "all" },
  { label: "批准推送", value: "true" },
  { label: "拒绝推送", value: "false" }
];

const EMAIL_STATUS_OPTIONS: FilterOption[] = [
  { label: "全部状态", value: "" },
  { label: "发送失败", value: "failed" },
  { label: "已发送", value: "sent" },
  { label: "已跳过", value: "skipped" }
];

export function CandidatesPage() {
  return <EventFlowPage kind="candidates" />;
}

export function AiAssessmentsPage() {
  return <EventFlowPage kind="ai" />;
}

export function PushDecisionsPage() {
  return <EventFlowPage kind="decisions" />;
}

export function EmailDeliveriesPage() {
  return <EventFlowPage kind="emails" />;
}

function EventFlowPage({ kind }: { kind: EventFlowKind }) {
  const [page, setPage] = useState(0);
  const [limit, setLimit] = useState(DEFAULT_PAGE_LIMIT);
  const [filter, setFilter] = useState(kind === "decisions" ? "all" : "");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<ApiRecord | null>(null);
  const offset = page * limit;
  const config = pageConfig(kind);

  const listQuery = useQuery<ApiRecord[]>({
    queryKey: ["event-flow", kind, page, filter],
    queryFn: () =>
      config.list({
        limit,
        offset,
        eventType: kind === "candidates" || kind === "ai" ? filter : undefined,
        shouldPush: kind === "decisions" ? filter : undefined,
        status: kind === "emails" ? filter : undefined
      })
  });

  const detailQuery = useQuery<ApiRecord>({
    queryKey: ["event-flow", kind, selected?.id, "detail"],
    queryFn: () => config.detail(Number(selected?.id)),
    enabled: Boolean(selected)
  });

  const rows = useMemo(() => {
    const rawRows = (listQuery.data ?? []) as ApiRecord[];
    if (!search.trim()) {
      return rawRows;
    }
    const needle = search.trim().toLowerCase();
    return rawRows.filter((row) => JSON.stringify(row).toLowerCase().includes(needle));
  }, [listQuery.data, search]);

  return (
    <section className="panel page-panel">
      <div className="panel-header page-panel-header">
        <div>
          <span className="eyebrow">Event Flow</span>
          <h2>{config.title}</h2>
          <p>{config.description}</p>
        </div>
      </div>
      <FilterBar
        searchLabel="表内搜索"
        searchValue={search}
        onSearchChange={setSearch}
        filterLabel={config.filterLabel}
        filterValue={filter}
        filterOptions={config.filterOptions}
        onFilterChange={(value) => {
          setPage(0);
          setFilter(value);
        }}
        page={page}
        limit={limit}
        rowCount={(listQuery.data ?? []).length}
        onPageChange={setPage}
        onRefresh={() => listQuery.refetch()}
      />
      <DataTable
        rows={rows}
        columns={config.columns}
        rowKey={(row) => row.id}
        loading={listQuery.isLoading}
        error={listQuery.isError}
        emptyText="没有符合条件的记录"
        onRowClick={(row) => setSelected(row)}
      />
      <PaginationBar
        page={page}
        limit={limit}
        rowCount={(listQuery.data ?? []).length}
        onPageChange={setPage}
        onRefresh={() => listQuery.refetch()}
        onLimitChange={setLimit}
      />
      <EventDetailDrawer
        kind={kind}
        title={config.detailTitle(detailQuery.data ?? selected)}
        selected={detailQuery.data ?? selected}
        loading={detailQuery.isLoading}
        onClose={() => setSelected(null)}
      />
    </section>
  );
}

function EventDetailDrawer({
  kind,
  title,
  selected,
  loading,
  onClose
}: {
  kind: EventFlowKind;
  title: string;
  selected: ApiRecord | null | undefined;
  loading: boolean;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const retryMutation = useMutation({
    mutationFn: (id: number) => retryEmailDelivery(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["event-flow", "emails"] })
  });

  return (
    <DetailDrawer
      open={Boolean(selected)}
      title={title}
      onClose={onClose}
      footer={
        kind === "emails" && selected ? (
          <RoleGate permission="email:retry">
            <button
              className="primary-button compact"
              type="button"
              disabled={retryMutation.isPending}
              onClick={() => retryMutation.mutate(Number(selected.id))}
            >
              <RotateCcw size={16} />
              {retryMutation.isPending ? "正在重试" : "重试邮件"}
            </button>
          </RoleGate>
        ) : null
      }
    >
      {loading || !selected ? (
        <div className="empty-state compact-state">正在加载详情</div>
      ) : (
        <DetailContent kind={kind} row={selected} />
      )}
    </DetailDrawer>
  );
}

function DetailContent({ kind, row }: { kind: EventFlowKind; row: ApiRecord }) {
  if (kind === "candidates") {
    const candidate = row as CandidateEvent;
    return (
      <>
        <DetailGrid
          items={[
            { label: "标准化事件 ID", value: candidate.normalized_event_id },
            { label: "事件类型", value: formatEventType(candidate.event_type) },
            { label: "规则 ID", value: candidate.rule_id },
            { label: "规则分", value: candidate.rule_score },
            { label: "创建时间", value: formatTime(candidate.created_at) }
          ]}
        />
        <Section title="证据 JSON">
          <JsonBlock value={candidate.evidence_json} />
        </Section>
      </>
    );
  }
  if (kind === "ai") {
    const assessment = row as AIAssessment;
    return (
      <>
        <DetailGrid
          items={[
            { label: "候选事件 ID", value: assessment.candidate_event_id },
            { label: "事件类型", value: assessment.event_type_label ?? formatEventType(assessment.event_type) },
            { label: "利好分", value: assessment.bullish_score },
            { label: "置信分", value: assessment.confidence_score },
            {
              label: "影响周期",
              value: assessment.impact_horizon_label ?? formatImpactHorizon(assessment.impact_horizon)
            },
            { label: "模型版本", value: assessment.model_version },
            { label: "提示词版本", value: assessment.prompt_version }
          ]}
        />
        <Section title="中文摘要">{assessment.cn_summary}</Section>
        <Section title="利好理由">{assessment.cn_bullish_reason}</Section>
        <Section title="风险提示">{assessment.cn_risk_note}</Section>
        <Section title="风险标记">
          <TagList values={assessment.risk_flags_labels ?? labelsFromRiskFlags(assessment.risk_flags_json)} />
        </Section>
        <Section title="证据摘要">
          {assessment.evidence_summary}
        </Section>
      </>
    );
  }
  if (kind === "decisions") {
    const decision = row as PushDecision;
    return (
      <>
        <DetailGrid
          items={[
            { label: "AI 评分 ID", value: decision.ai_assessment_id },
            { label: "Ticker", value: decision.ticker ?? "未知" },
            { label: "事件类型", value: formatEventType(decision.event_type) },
            { label: "是否推送", value: <StatusBadge value={decision.should_push} /> },
            { label: "决策时间", value: formatTime(decision.decided_at) }
          ]}
        />
        <Section title="决策原因">{decision.decision_reason}</Section>
        <Section title="阈值快照">
          <JsonBlock value={decision.threshold_snapshot_json} />
        </Section>
      </>
    );
  }
  const delivery = row as EmailDelivery;
  return (
    <>
      <DetailGrid
        items={[
          { label: "推送决策 ID", value: delivery.push_decision_id },
          { label: "收件组", value: delivery.recipient_group },
          { label: "状态", value: <StatusBadge value={delivery.status} /> },
          { label: "重试次数", value: delivery.retry_count },
          { label: "发送时间", value: formatTime(delivery.sent_at) },
          { label: "失败原因", value: delivery.failure_reason ?? "无" }
        ]}
      />
      <Section title="主题">{delivery.subject}</Section>
      <Section title="收件人快照">
        <JsonBlock value={delivery.recipient_snapshot} />
      </Section>
    </>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="detail-section">
      <h3>{title}</h3>
      <div>{children}</div>
    </section>
  );
}

function TagList({ values }: { values: string[] }) {
  if (!values.length) {
    return <span>无</span>;
  }
  return (
    <div className="tag-list">
      {values.map((value) => (
        <span key={value}>{value}</span>
      ))}
    </div>
  );
}

function pageConfig(kind: EventFlowKind): EventFlowConfig {
  if (kind === "candidates") {
    return {
      title: "候选事件",
      description: "查看规则命中的候选事件、规则分和证据摘要。",
      filterLabel: "事件类型",
      filterOptions: EVENT_TYPE_OPTIONS,
      list: (params) => listCandidates(params).then(toRecords),
      detail: (id) => getCandidate(id).then(toRecord),
      detailTitle: (row?: ApiRecord | null) => `候选事件 #${row?.id ?? ""}`,
      columns: [
        col("id", "ID", (row) => row.id, "72px"),
        col("event_type", "事件类型", (row) => formatEventType(row.event_type)),
        col("rule_id", "规则", (row) => text(row.rule_id)),
        col("rule_score", "规则分", (row) => text(row.rule_score), "92px"),
        col("created_at", "创建时间", (row) => formatTime(row.created_at), "180px")
      ]
    };
  }
  if (kind === "ai") {
    return {
      title: "AI 评分",
      description: "核查模型评分、中文解释、风险提示和证据摘要。",
      filterLabel: "事件类型",
      filterOptions: EVENT_TYPE_OPTIONS,
      list: (params) => listAiAssessments(params).then(toRecords),
      detail: (id) => getAiAssessment(id).then(toRecord),
      detailTitle: (row?: ApiRecord | null) => String((row as AIAssessment)?.cn_title ?? "AI 评分"),
      columns: [
        col("id", "ID", (row) => row.id, "72px"),
        col("cn_title", "中文标题", (row) => text(row.cn_title)),
        col("bullish_score", "利好分", (row) => text(row.bullish_score), "92px"),
        col("confidence_score", "置信分", (row) => text(row.confidence_score), "92px"),
        col("created_at", "创建时间", (row) => formatTime(row.created_at), "180px")
      ]
    };
  }
  if (kind === "decisions") {
    return {
      title: "推送决策",
      description: "查看阈值判断、拒绝原因和已批准推送。",
      filterLabel: "推送结果",
      filterOptions: BOOLEAN_OPTIONS,
      list: (params) => listPushDecisions(params).then(toRecords),
      detail: (id) => getPushDecision(id).then(toRecord),
      detailTitle: (row?: ApiRecord | null) => `推送决策 #${row?.id ?? ""}`,
      columns: [
        col("id", "ID", (row) => row.id, "72px"),
        col("ticker", "Ticker", (row) => text(row.ticker), "100px"),
        col("should_push", "推送", (row) => <StatusBadge value={row.should_push} />, "98px"),
        col("decision_reason", "原因", (row) => text(row.decision_reason)),
        col("decided_at", "决策时间", (row) => formatTime(row.decided_at), "180px")
      ]
    };
  }
  return {
    title: "邮件记录",
    description: "查看邮件发送状态、失败原因和重试次数。",
    filterLabel: "发送状态",
    filterOptions: EMAIL_STATUS_OPTIONS,
    list: (params) => listEmailDeliveries(params).then(toRecords),
    detail: (id) => getEmailDelivery(id).then(toRecord),
    detailTitle: (row?: ApiRecord | null) => String((row as EmailDelivery)?.subject ?? "邮件记录"),
    columns: [
      col("id", "ID", (row) => row.id, "72px"),
      col("subject", "主题", (row) => text(row.subject)),
      col("status", "状态", (row) => <StatusBadge value={row.status} />, "100px"),
      col("retry_count", "重试", (row) => text(row.retry_count), "78px"),
      col("created_at", "创建时间", (row) => formatTime(row.created_at), "180px")
    ]
  };
}

function col(
  key: string,
  header: string,
  render: (row: ApiRecord) => ReactNode,
  width?: string
): Column<ApiRecord> {
  return { key, header, render, width };
}

function formatTime(value: unknown) {
  if (typeof value !== "string" || !value) {
    return "未知";
  }
  return value.replace("T", " ").slice(0, 19);
}

function toRecord<T extends ApiRecord>(value: T): ApiRecord {
  return value;
}

function toRecords<T extends ApiRecord>(values: T[]): ApiRecord[] {
  return values;
}

function text(value: unknown) {
  if (value === null || value === undefined || value === "") {
    return "未知";
  }
  return String(value);
}

function formatEventType(value: unknown) {
  const raw = text(value);
  return EVENT_TYPE_LABELS[raw] ?? raw;
}

function formatImpactHorizon(value: unknown) {
  const raw = text(value);
  return IMPACT_HORIZON_LABELS[raw] ?? raw;
}

function labelsFromRiskFlags(value: unknown) {
  if (!Array.isArray(value)) {
    return [];
  }
  const labels: Record<string, string> = {
    source_trust_medium_or_low: "来源可信度偏低",
    content_quality_moderate: "正文质量一般",
    invalid_risk_flags: "风险标记格式异常"
  };
  return value.map((item) => labels[String(item)] ?? String(item));
}
