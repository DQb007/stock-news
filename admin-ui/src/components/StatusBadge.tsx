const STATUS_CN: Record<string, string> = {
  open: "待处理",
  failed: "失败",
  succeeded: "成功",
  running: "运行中",
  queued: "已入队",
  replayed: "已重放",
  ignored: "已忽略",
  sent: "已发送",
  true: "是",
  false: "否"
};

export function statusText(status: unknown) {
  const key = String(status);
  return STATUS_CN[key] ?? key;
}

export function StatusBadge({ value }: { value: unknown }) {
  const key = String(value);
  const tone =
    key === "failed" || key === "open" || key === "false"
      ? "danger"
      : key === "running" || key === "queued"
        ? "warning"
        : "success";
  return <span className={`status-badge status-badge--${tone}`}>{statusText(value)}</span>;
}
