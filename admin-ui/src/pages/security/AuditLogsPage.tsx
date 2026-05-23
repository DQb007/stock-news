import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { getAuditLog, listAuditLogs } from "../../api/adminResources";
import type { AuditLog } from "../../api/types";
import { Column, DataTable } from "../../components/DataTable";
import { DetailDrawer, DetailGrid } from "../../components/DetailDrawer";
import { FilterBar, FilterOption, PaginationBar } from "../../components/FilterBar";
import { JsonBlock } from "../../components/JsonBlock";
import { StatusBadge } from "../../components/StatusBadge";

const DEFAULT_PAGE_LIMIT = 20;
const STATUS_OPTIONS: FilterOption[] = [
  { label: "全部状态", value: "" },
  { label: "成功", value: "succeeded" },
  { label: "失败", value: "failed" }
];

export function AuditLogsPage() {
  const [page, setPage] = useState(0);
  const [limit, setLimit] = useState(DEFAULT_PAGE_LIMIT);
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<AuditLog | null>(null);
  const logs = useQuery({
    queryKey: ["audit-logs", page, status, search],
    queryFn: () =>
      listAuditLogs({
        limit,
        offset: page * limit,
        status,
        actorEmail: search.includes("@") ? search : undefined,
        action: !search.includes("@") ? search : undefined
      })
  });
  const detail = useQuery({
    queryKey: ["audit-log", selected?.id],
    queryFn: () => getAuditLog(Number(selected?.id)),
    enabled: Boolean(selected)
  });
  const active = detail.data ?? selected;

  return (
    <section className="panel page-panel">
      <div className="panel-header page-panel-header">
        <div>
          <span className="eyebrow">Security</span>
          <h2>审计日志</h2>
          <p>查看后台写操作的操作者、资源、结果和脱敏快照。</p>
        </div>
      </div>
      <FilterBar
        searchLabel="邮箱或动作"
        searchValue={search}
        onSearchChange={(value) => {
          setPage(0);
          setSearch(value);
        }}
        filterLabel="状态"
        filterValue={status}
        filterOptions={STATUS_OPTIONS}
        onFilterChange={(value) => {
          setPage(0);
          setStatus(value);
        }}
        page={page}
        limit={limit}
        rowCount={logs.data?.length ?? 0}
        onPageChange={setPage}
        onRefresh={() => logs.refetch()}
      />
      <DataTable
        rows={logs.data ?? []}
        columns={columns}
        rowKey={(row) => row.id}
        loading={logs.isLoading}
        error={logs.isError}
        onRowClick={setSelected}
      />
      <PaginationBar
        page={page}
        limit={limit}
        rowCount={logs.data?.length ?? 0}
        onPageChange={setPage}
        onRefresh={() => logs.refetch()}
        onLimitChange={setLimit}
      />
      <DetailDrawer
        open={Boolean(active)}
        title={`审计日志 #${active?.id ?? ""}`}
        onClose={() => setSelected(null)}
      >
        {active ? (
          <>
            <DetailGrid
              items={[
                { label: "操作者", value: active.actor_email ?? "系统" },
                { label: "角色", value: active.actor_role ?? "未知" },
                { label: "动作", value: active.action },
                { label: "资源", value: `${active.resource_type} ${active.resource_id ?? ""}` },
                { label: "状态", value: <StatusBadge value={active.status} /> },
                { label: "路径", value: active.path ?? "未知" },
                { label: "IP", value: active.request_ip ?? "未知" },
                { label: "时间", value: formatTime(active.created_at) }
              ]}
            />
            <section className="detail-section">
              <h3>After JSON</h3>
              <JsonBlock value={active.after_json} />
            </section>
            <section className="detail-section">
              <h3>Before JSON</h3>
              <JsonBlock value={active.before_json} />
            </section>
            {active.error_message ? (
              <section className="detail-section">
                <h3>错误信息</h3>
                <div className="form-error">{active.error_message}</div>
              </section>
            ) : null}
          </>
        ) : null}
      </DetailDrawer>
    </section>
  );
}

const columns: Column<AuditLog>[] = [
  col("id", "ID", (row) => row.id, "72px"),
  col("actor", "操作者", (row) => row.actor_email ?? "系统"),
  col("action", "动作", (row) => row.action),
  col("resource", "资源", (row) => row.resource_type),
  col("status", "状态", (row) => <StatusBadge value={row.status} />, "90px"),
  col("created", "时间", (row) => formatTime(row.created_at), "180px")
];

function col<T>(key: string, header: string, render: (row: T) => React.ReactNode, width?: string): Column<T> {
  return { key, header, render, width };
}

function formatTime(value: string | null | undefined) {
  return value ? value.replace("T", " ").slice(0, 19) : "未知";
}
