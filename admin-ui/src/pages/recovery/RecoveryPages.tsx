import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  getDeadLetter,
  getPipelineTrace,
  ignoreDeadLetter,
  listDeadLetters,
  listPipelineTraces,
  replayDeadLetter
} from "../../api/adminResources";
import type { ApiRecord, DeadLetter, PipelineTrace } from "../../api/types";
import { Column, DataTable } from "../../components/DataTable";
import { DetailDrawer, DetailGrid } from "../../components/DetailDrawer";
import { FilterBar, FilterOption, PaginationBar } from "../../components/FilterBar";
import { JsonBlock } from "../../components/JsonBlock";
import { StatusBadge } from "../../components/StatusBadge";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { RoleGate } from "../../components/RoleGate";

const DEFAULT_PAGE_LIMIT = 20;
const STATUS_OPTIONS: FilterOption[] = [
  { label: "全部状态", value: "" },
  { label: "失败", value: "failed" },
  { label: "运行中", value: "running" },
  { label: "成功", value: "succeeded" },
  { label: "待处理", value: "open" },
  { label: "已重放", value: "replayed" },
  { label: "已忽略", value: "ignored" }
];

export function PipelineTracesPage() {
  const [page, setPage] = useState(0);
  const [limit, setLimit] = useState(DEFAULT_PAGE_LIMIT);
  const [status, setStatus] = useState("");
  const [selected, setSelected] = useState<PipelineTrace | null>(null);
  const traces = useQuery({
    queryKey: ["pipeline-traces", page, status],
    queryFn: () =>
      listPipelineTraces({ limit, offset: page * limit, status })
  });
  const detail = useQuery({
    queryKey: ["pipeline-trace", selected?.id],
    queryFn: () => getPipelineTrace(Number(selected?.id)),
    enabled: Boolean(selected)
  });

  return (
    <section className="panel page-panel">
      <PageTitle title="流水线追踪" description="排查任务执行状态、耗时、输入和输出。" />
      <FilterBar
        filterLabel="状态"
        filterValue={status}
        filterOptions={STATUS_OPTIONS}
        onFilterChange={(value) => {
          setPage(0);
          setStatus(value);
        }}
        page={page}
        limit={limit}
        rowCount={traces.data?.length ?? 0}
        onPageChange={setPage}
        onRefresh={() => traces.refetch()}
      />
      <DataTable
        rows={traces.data ?? []}
        columns={traceColumns}
        rowKey={(row) => row.id}
        loading={traces.isLoading}
        error={traces.isError}
        onRowClick={setSelected}
      />
      <PaginationBar
        page={page}
        limit={limit}
        rowCount={traces.data?.length ?? 0}
        onPageChange={setPage}
        onRefresh={() => traces.refetch()}
        onLimitChange={setLimit}
      />
      <TraceDrawer row={detail.data ?? selected} loading={detail.isLoading} onClose={() => setSelected(null)} />
    </section>
  );
}

export function DeadLettersPage() {
  const queryClient = useQueryClient();
  const [page, setPage] = useState(0);
  const [limit, setLimit] = useState(DEFAULT_PAGE_LIMIT);
  const [status, setStatus] = useState("open");
  const [selected, setSelected] = useState<DeadLetter | null>(null);
  const [confirm, setConfirm] = useState<"replay" | "ignore" | null>(null);
  const deadLetters = useQuery({
    queryKey: ["dead-letters", page, status],
    queryFn: () => listDeadLetters({ limit, offset: page * limit, status })
  });
  const detail = useQuery({
    queryKey: ["dead-letter", selected?.id],
    queryFn: () => getDeadLetter(Number(selected?.id)),
    enabled: Boolean(selected)
  });
  const action = useMutation({
    mutationFn: async () => {
      if (!selected || !confirm) {
        return null;
      }
      return confirm === "replay" ? replayDeadLetter(selected.id) : ignoreDeadLetter(selected.id);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["dead-letters"] });
      setConfirm(null);
      setSelected(null);
    }
  });
  const active = detail.data ?? selected;

  return (
    <section className="panel page-panel">
      <PageTitle title="死信任务" description="对最终失败的队列任务执行重放或忽略。" />
      <FilterBar
        filterLabel="状态"
        filterValue={status}
        filterOptions={STATUS_OPTIONS}
        onFilterChange={(value) => {
          setPage(0);
          setStatus(value);
        }}
        page={page}
        limit={limit}
        rowCount={deadLetters.data?.length ?? 0}
        onPageChange={setPage}
        onRefresh={() => deadLetters.refetch()}
      />
      <DataTable
        rows={deadLetters.data ?? []}
        columns={deadLetterColumns}
        rowKey={(row) => row.id}
        loading={deadLetters.isLoading}
        error={deadLetters.isError}
        onRowClick={setSelected}
      />
      <PaginationBar
        page={page}
        limit={limit}
        rowCount={deadLetters.data?.length ?? 0}
        onPageChange={setPage}
        onRefresh={() => deadLetters.refetch()}
        onLimitChange={setLimit}
      />
      <DetailDrawer
        open={Boolean(active)}
        title={`死信任务 #${active?.id ?? ""}`}
        onClose={() => setSelected(null)}
        footer={
          active ? (
            <RoleGate permission="dead_letter:replay">
              <div className="drawer-actions">
                <button className="primary-button compact" type="button" onClick={() => setConfirm("replay")}>
                  重放任务
                </button>
                <button className="danger-button compact" type="button" onClick={() => setConfirm("ignore")}>
                  忽略任务
                </button>
              </div>
            </RoleGate>
          ) : null
        }
      >
        {!active ? (
          <div className="empty-state compact-state">正在加载详情</div>
        ) : (
          <>
            <DetailGrid
              items={[
                { label: "失败队列", value: active.failed_queue },
                { label: "任务名", value: active.task_name ?? "未知" },
                { label: "状态", value: <StatusBadge value={active.status} /> },
                { label: "异常类型", value: active.exc_type ?? "未知" },
                { label: "异常信息", value: active.exc_message ?? "无" },
                { label: "重放 Job", value: active.replayed_job_id ?? "无" }
              ]}
            />
            <JsonBlock value={active.payload_json} />
          </>
        )}
      </DetailDrawer>
      <ConfirmDialog
        open={Boolean(confirm)}
        title={confirm === "replay" ? "确认重放死信任务" : "确认忽略死信任务"}
        body="该操作会写入审计日志；失败时页面不会乐观更新。"
        confirmText={confirm === "replay" ? "重放" : "忽略"}
        busy={action.isPending}
        onCancel={() => setConfirm(null)}
        onConfirm={() => action.mutate()}
      />
    </section>
  );
}

function TraceDrawer({
  row,
  loading,
  onClose
}: {
  row?: PipelineTrace | null;
  loading: boolean;
  onClose: () => void;
}) {
  return (
    <DetailDrawer
      open={Boolean(row)}
      title={`Trace #${row?.id ?? ""}`}
      onClose={onClose}
    >
      {loading || !row ? (
        <div className="empty-state compact-state">正在加载详情</div>
      ) : (
        <>
          <DetailGrid
            items={[
              { label: "任务名", value: row.task_name },
              { label: "队列", value: row.queue_name ?? "未知" },
              { label: "状态", value: <StatusBadge value={row.status} /> },
              { label: "实体", value: `${row.entity_type ?? "unknown"} #${row.entity_id ?? "-"}` },
              { label: "耗时", value: row.duration_ms === null ? "未知" : `${row.duration_ms} ms` },
              { label: "错误", value: row.error_message ?? "无" }
            ]}
          />
          <section className="detail-section">
            <h3>Payload</h3>
            <JsonBlock value={row.payload_json} />
          </section>
          <section className="detail-section">
            <h3>Result</h3>
            <JsonBlock value={row.result_json} />
          </section>
        </>
      )}
    </DetailDrawer>
  );
}

function PageTitle({ title, description }: { title: string; description: string }) {
  return (
    <div className="panel-header page-panel-header">
      <div>
        <span className="eyebrow">Recovery</span>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
    </div>
  );
}

const traceColumns: Column<PipelineTrace>[] = [
  col("id", "ID", (row) => row.id, "72px"),
  col("task", "任务", (row) => row.task_name),
  col("queue", "队列", (row) => row.queue_name ?? "未知"),
  col("status", "状态", (row) => <StatusBadge value={row.status} />, "100px"),
  col("duration", "耗时", (row) => (row.duration_ms === null ? "未知" : `${row.duration_ms} ms`), "100px")
];

const deadLetterColumns: Column<DeadLetter>[] = [
  col("id", "ID", (row) => row.id, "72px"),
  col("queue", "队列", (row) => row.failed_queue),
  col("task", "任务", (row) => row.task_name ?? "未知"),
  col("status", "状态", (row) => <StatusBadge value={row.status} />, "100px"),
  col("error", "错误", (row) => row.exc_message ?? "无")
];

function col<T>(key: string, header: string, render: (row: T) => React.ReactNode, width?: string): Column<T> {
  return { key, header, render, width };
}
