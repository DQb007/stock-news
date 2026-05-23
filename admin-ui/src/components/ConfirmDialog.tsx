import { AlertTriangle } from "lucide-react";

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  body: string;
  confirmText?: string;
  busy?: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}

export function ConfirmDialog({
  open,
  title,
  body,
  confirmText = "确认",
  busy = false,
  onCancel,
  onConfirm
}: ConfirmDialogProps) {
  if (!open) {
    return null;
  }

  return (
    <div className="dialog-layer" role="presentation">
      <button className="dialog-backdrop" type="button" onClick={onCancel} aria-label="取消" />
      <section className="confirm-dialog" role="dialog" aria-modal="true" aria-label={title}>
        <div className="dialog-icon">
          <AlertTriangle size={20} />
        </div>
        <h2>{title}</h2>
        <p>{body}</p>
        <div className="dialog-actions">
          <button className="ghost-button text-button" type="button" onClick={onCancel}>
            取消
          </button>
          <button className="danger-button" type="button" disabled={busy} onClick={onConfirm}>
            {busy ? "处理中" : confirmText}
          </button>
        </div>
      </section>
    </div>
  );
}
