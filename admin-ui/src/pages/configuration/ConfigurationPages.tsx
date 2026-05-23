import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Edit3, Pause, Play, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import {
  createAdminUser,
  deleteRecipient,
  deleteSource,
  deleteSymbol,
  listAdminUsers,
  listRecipients,
  listSources,
  listSymbols,
  resetAdminUserPassword,
  setAdminUserEnabled,
  setAdminUserRole,
  setRecipientEnabled,
  setSourceEnabled,
  setSymbolEnabled,
  upsertRecipient,
  upsertSource,
  upsertSymbol
} from "../../api/adminResources";
import { ApiError } from "../../api/client";
import type { AdminUser, ApiRecord, EmailRecipient, NewsSource, WatchlistSymbol } from "../../api/types";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { Column, DataTable } from "../../components/DataTable";
import { DetailDrawer, DetailGrid } from "../../components/DetailDrawer";
import { FilterBar, PaginationBar } from "../../components/FilterBar";
import { FormField, ResourceFormDrawer } from "../../components/ResourceFormDrawer";
import { RoleGate } from "../../components/RoleGate";
import { StatusBadge } from "../../components/StatusBadge";
import { JsonBlock } from "../../components/JsonBlock";

const ENABLED_OPTIONS = [
  { label: "全部", value: "all" },
  { label: "启用", value: "true" },
  { label: "停用", value: "false" }
];

const adminUserColumns: Column<AdminUser>[] = [
  col("email", "邮箱", (row) => row.email),
  col("role", "角色", (row) => roleLabel(row.role), "100px"),
  col("enabled", "状态", (row) => <StatusBadge value={row.enabled} />, "90px"),
  col("last_login", "最后登录", (row) => formatTime(row.last_login_at), "180px")
];

export function WatchlistPage() {
  return (
    <ResourcePage<WatchlistSymbol>
      kind="watchlist"
      title="自选股"
      description="维护美股自选股池、公司名称、别名和优先级。"
      queryKey="watchlist"
      list={(enabled) => listSymbols({ limit: 200, offset: 0, enabled })}
      save={upsertSymbol}
      setEnabled={(row, enabled) => setSymbolEnabled(row.ticker, enabled)}
      remove={(row) => deleteSymbol(row.ticker)}
      rowLabel={(row) => row.ticker}
      columns={[
        col("ticker", "Ticker", (row) => row.ticker, "100px"),
        col("company", "公司", (row) => row.company_name),
        col("sector", "行业", (row) => row.sector ?? "未知"),
        col("weight", "权重", (row) => row.priority_weight, "80px"),
        col("enabled", "状态", (row) => <StatusBadge value={row.enabled} />, "90px")
      ]}
      fields={[
        { name: "ticker", label: "Ticker", required: true },
        { name: "company_name", label: "公司名", required: true },
        { name: "aliases", label: "别名，逗号分隔" },
        { name: "sector", label: "行业" },
        { name: "priority_weight", label: "优先级权重", type: "number" },
        { name: "enabled", label: "启用", type: "checkbox" }
      ]}
    />
  );
}

export function SourcesPage() {
  return (
    <ResourcePage<NewsSource>
      kind="sources"
      title="新闻源"
      description="维护 RSS、公司 IR、SEC EDGAR 等新闻来源。"
      queryKey="sources"
      list={(enabled) => listSources({ limit: 200, offset: 0, enabled })}
      save={upsertSource}
      setEnabled={(row, enabled) => setSourceEnabled(row.name, enabled)}
      remove={(row) => deleteSource(row.name)}
      rowLabel={(row) => row.name}
      columns={[
        col("name", "名称", (row) => row.name),
        col("type", "类型", (row) => row.source_type, "110px"),
        col("trust", "可信度", (row) => row.trust_level, "90px"),
        col("interval", "间隔", (row) => `${row.fetch_interval_seconds}s`, "90px"),
        col("enabled", "状态", (row) => <StatusBadge value={row.enabled} />, "90px")
      ]}
      fields={[
        { name: "name", label: "名称", required: true },
        { name: "source_type", label: "类型", required: true },
        { name: "trust_level", label: "可信度", type: "number" },
        { name: "fetch_interval_seconds", label: "抓取间隔秒", type: "number" },
        { name: "config_json", label: "配置 JSON", type: "textarea" },
        { name: "enabled", label: "启用", type: "checkbox" }
      ]}
      extraDetail={(row) => <JsonBlock value={row.config_json} />}
    />
  );
}

export function RecipientsPage() {
  return (
    <ResourcePage<EmailRecipient>
      kind="recipients"
      title="收件人"
      description="维护内部邮件接收人和分组。"
      queryKey="recipients"
      list={(enabled) => listRecipients({ limit: 200, offset: 0, enabled })}
      save={upsertRecipient}
      setEnabled={(row, enabled) => setRecipientEnabled(row.email, enabled)}
      remove={(row) => deleteRecipient(row.email)}
      rowLabel={(row) => row.email}
      columns={[
        col("email", "邮箱", (row) => row.email),
        col("name", "姓名", (row) => row.name ?? "未知"),
        col("group", "分组", (row) => row.recipient_group),
        col("enabled", "状态", (row) => <StatusBadge value={row.enabled} />, "90px")
      ]}
      fields={[
        { name: "email", label: "邮箱", required: true },
        { name: "name", label: "姓名" },
        { name: "recipient_group", label: "分组" },
        { name: "notes", label: "备注" },
        { name: "enabled", label: "启用", type: "checkbox" }
      ]}
    />
  );
}

export function AdminUsersPage() {
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState<AdminUser | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [passwordOpen, setPasswordOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const users = useQuery({ queryKey: ["admin-users"], queryFn: listAdminUsers });
  const create = useMutation({
    mutationFn: createAdminUser,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      setFormOpen(false);
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : "保存失败")
  });
  const update = useMutation({
    mutationFn: ({ email, role, enabled }: { email: string; role?: string; enabled?: boolean }) =>
      role ? setAdminUserRole(email, role) : setAdminUserEnabled(email, Boolean(enabled)),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin-users"] })
  });
  const reset = useMutation({
    mutationFn: ({ email, password }: { email: string; password: string }) =>
      resetAdminUserPassword(email, password),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      setPasswordOpen(false);
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : "重置失败")
  });

  return (
    <section className="panel page-panel">
      <ResourceHeader title="后台用户" description="管理后台账号、角色和启用状态。">
        <RoleGate permission="admin_users:write">
          <button className="primary-button compact" type="button" onClick={() => setFormOpen(true)}>
            <Plus size={16} />
            新增用户
          </button>
        </RoleGate>
      </ResourceHeader>
      <DataTable
        rows={users.data ?? []}
        columns={adminUserColumns}
        rowKey={(row) => row.id}
        loading={users.isLoading}
        error={users.isError}
        onRowClick={setSelected}
      />
      <DetailDrawer
        open={Boolean(selected)}
        title={selected?.email ?? "后台用户"}
        onClose={() => setSelected(null)}
        footer={
          selected ? (
            <RoleGate permission="admin_users:write">
              <div className="drawer-actions">
                <button
                  className="ghost-button text-button"
                  type="button"
                  onClick={() => update.mutate({ email: selected.email, enabled: !selected.enabled })}
                >
                  {selected.enabled ? "停用" : "启用"}
                </button>
                <button
                  className="ghost-button text-button"
                  type="button"
                  onClick={() => update.mutate({ email: selected.email, role: selected.role === "admin" ? "operator" : "admin" })}
                >
                  切换角色
                </button>
                <button className="primary-button compact" type="button" onClick={() => setPasswordOpen(true)}>
                  重置密码
                </button>
              </div>
            </RoleGate>
          ) : null
        }
      >
        {selected ? (
          <DetailGrid
            items={[
              { label: "邮箱", value: selected.email },
              { label: "角色", value: roleLabel(selected.role) },
              { label: "状态", value: <StatusBadge value={selected.enabled} /> },
              { label: "最后登录", value: formatTime(selected.last_login_at) }
            ]}
          />
        ) : null}
      </DetailDrawer>
      <ResourceFormDrawer
        open={formOpen}
        title="新增后台用户"
        fields={[
          { name: "email", label: "邮箱", required: true },
          { name: "password", label: "密码", type: "password", required: true },
          {
            name: "role",
            label: "角色",
            type: "select",
            options: [
              { label: "只读", value: "viewer" },
              { label: "运维", value: "operator" },
              { label: "管理员", value: "admin" }
            ]
          },
          { name: "enabled", label: "启用", type: "checkbox" }
        ]}
        initialValues={{ role: "viewer", enabled: true }}
        error={error}
        busy={create.isPending}
        onClose={() => setFormOpen(false)}
        onSubmit={(payload) => create.mutate(payload)}
      />
      <ResourceFormDrawer
        open={passwordOpen}
        title="重置密码"
        fields={[{ name: "password", label: "新密码", type: "password", required: true }]}
        error={error}
        busy={reset.isPending}
        onClose={() => setPasswordOpen(false)}
        onSubmit={(payload) => selected && reset.mutate({ email: selected.email, password: String(payload.password) })}
      />
    </section>
  );
}

function ResourcePage<T extends ApiRecord & { enabled: boolean }>({
  title,
  description,
  queryKey,
  list,
  save,
  setEnabled,
  remove,
  rowLabel,
  columns,
  fields,
  extraDetail
}: {
  kind: string;
  title: string;
  description: string;
  queryKey: string;
  list: (enabled: string) => Promise<T[]>;
  save: (payload: Record<string, unknown>) => Promise<T>;
  setEnabled: (row: T, enabled: boolean) => Promise<T>;
  remove: (row: T) => Promise<unknown>;
  rowLabel: (row: T) => string;
  columns: Column<T>[];
  fields: FormField[];
  extraDetail?: (row: T) => React.ReactNode;
}) {
  const queryClient = useQueryClient();
  const [enabled, setEnabledFilter] = useState("all");
  const [page, setPage] = useState(0);
  const [limit, setLimit] = useState(20);
  const [selected, setSelected] = useState<T | null>(null);
  const [editing, setEditing] = useState<T | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const query = useQuery({ queryKey: [queryKey, enabled], queryFn: () => list(enabled) });
  const allRows = query.data ?? [];
  const visibleRows = allRows.slice(page * limit, page * limit + limit);
  const canNextPage = (page + 1) * limit < allRows.length;
  const saveMutation = useMutation({
    mutationFn: save,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [queryKey] });
      setEditing(null);
      setError(null);
    },
    onError: (err) => setError(err instanceof ApiError ? err.detail : "保存失败")
  });
  const toggleMutation = useMutation({
    mutationFn: ({ row, next }: { row: T; next: boolean }) => setEnabled(row, next),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [queryKey] })
  });
  const deleteMutation = useMutation({
    mutationFn: remove,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: [queryKey] });
      setConfirmDelete(null);
      setSelected(null);
    }
  });
  const tableColumns: Column<T>[] = [
    ...columns,
    col(
      "actions",
      "操作",
      (row) => (
        <RoleGate permission="config:write">
          <div className="row-actions" onClick={(event) => event.stopPropagation()}>
            <button className="row-action row-action--primary" type="button" onClick={() => setEditing(row)}>
              <Edit3 size={14} />
              编辑
            </button>
            <button
              className="row-action"
              type="button"
              onClick={() => toggleMutation.mutate({ row, next: !row.enabled })}
              disabled={toggleMutation.isPending}
            >
              {row.enabled ? <Pause size={14} /> : <Play size={14} />}
              {row.enabled ? "停用" : "启用"}
            </button>
            <button className="row-action row-action--danger" type="button" onClick={() => setConfirmDelete(row)}>
              <Trash2 size={14} />
              删除
            </button>
          </div>
        </RoleGate>
      ),
      "230px"
    )
  ];

  return (
    <section className="panel page-panel">
      <ResourceHeader title={title} description={description}>
        <RoleGate permission="config:write">
          <button className="primary-button compact" type="button" onClick={() => setEditing({ enabled: true } as T)}>
            <Plus size={16} />
            新增
          </button>
        </RoleGate>
      </ResourceHeader>
      <FilterBar
        filterLabel="启用状态"
        filterValue={enabled}
        filterOptions={ENABLED_OPTIONS}
        onFilterChange={(value) => {
          setPage(0);
          setEnabledFilter(value);
        }}
        page={page}
        limit={limit}
        rowCount={visibleRows.length}
        onPageChange={setPage}
        onRefresh={() => query.refetch()}
      />
      <DataTable
        rows={visibleRows}
        columns={tableColumns}
        rowKey={(row) => row.id}
        loading={query.isLoading}
        error={query.isError}
        onRowClick={setSelected}
      />
      <PaginationBar
        page={page}
        limit={limit}
        rowCount={visibleRows.length}
        totalCount={allRows.length}
        onPageChange={setPage}
        onRefresh={() => query.refetch()}
        canNextPage={canNextPage}
        onLimitChange={(nextLimit) => {
          setPage(0);
          setLimit(nextLimit);
        }}
      />
      <DetailDrawer
        open={Boolean(selected)}
        title={selected ? rowLabel(selected) : title}
        onClose={() => setSelected(null)}
      >
        {selected ? (
          <>
            <DetailGrid
              items={[
                { label: "ID", value: selected.id },
                { label: "状态", value: <StatusBadge value={selected.enabled} /> },
                { label: "资源", value: rowLabel(selected) }
              ]}
            />
            {extraDetail?.(selected)}
          </>
        ) : null}
      </DetailDrawer>
      <ResourceFormDrawer
        open={Boolean(editing)}
        title={editing?.id ? `编辑${title}` : `新增${title}`}
        fields={fields}
        initialValues={editing ?? {}}
        error={error}
        busy={saveMutation.isPending}
        onClose={() => setEditing(null)}
        onSubmit={(payload) => saveMutation.mutate(payload)}
      />
      <ConfirmDialog
        open={Boolean(confirmDelete)}
        title={`确认删除${title}`}
        body={confirmDelete ? `将删除 ${rowLabel(confirmDelete)}，操作失败时不会乐观更新。` : ""}
        confirmText="删除"
        busy={deleteMutation.isPending}
        onCancel={() => setConfirmDelete(null)}
        onConfirm={() => confirmDelete && deleteMutation.mutate(confirmDelete)}
      />
    </section>
  );
}

function ResourceHeader({ title, description, children }: { title: string; description: string; children?: React.ReactNode }) {
  return (
    <div className="panel-header page-panel-header">
      <div>
        <span className="eyebrow">Configuration</span>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
      {children}
    </div>
  );
}

function col<T>(key: string, header: string, render: (row: T) => React.ReactNode, width?: string): Column<T> {
  return { key, header, render, width };
}

function formatTime(value: string | null | undefined) {
  return value ? value.replace("T", " ").slice(0, 19) : "未知";
}

function roleLabel(role: string) {
  return role === "admin" ? "管理员" : role === "operator" ? "运维" : "只读";
}
