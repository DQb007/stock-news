import { X } from "lucide-react";
import type { ReactNode } from "react";

interface DetailDrawerProps {
  open: boolean;
  title: string;
  subtitle?: string;
  children: ReactNode;
  footer?: ReactNode;
  className?: string;
  onClose: () => void;
}

export function DetailDrawer({
  open,
  title,
  subtitle,
  children,
  footer,
  className,
  onClose
}: DetailDrawerProps) {
  if (!open) {
    return null;
  }

  return (
    <div className="drawer-layer" role="presentation">
      <button className="drawer-backdrop" type="button" onClick={onClose} aria-label="关闭详情" />
      <aside className={`detail-drawer${className ? ` ${className}` : ""}`} aria-label={title}>
        <header className="drawer-header">
          <div className="drawer-title-block">
            <span className="drawer-kicker">详情</span>
            <h2>{title}</h2>
            {subtitle ? <p>{subtitle}</p> : null}
          </div>
          <button className="icon-button" type="button" onClick={onClose} title="关闭">
            <X size={18} />
          </button>
        </header>
        <div className="drawer-body">{children}</div>
        {footer ? <footer className="drawer-footer">{footer}</footer> : null}
      </aside>
    </div>
  );
}

export function DetailGrid({
  items
}: {
  items: Array<{ label: string; value: ReactNode }>;
}) {
  return (
    <dl className="detail-grid">
      {items.map((item) => (
        <div key={item.label}>
          <dt>{item.label}</dt>
          <dd>{item.value ?? "无"}</dd>
        </div>
      ))}
    </dl>
  );
}
