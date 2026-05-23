import { StatusBadge } from "../components/StatusBadge";

interface PlaceholderPageProps {
  title: string;
  description: string;
}

export function PlaceholderPage({ title, description }: PlaceholderPageProps) {
  return (
    <section className="panel placeholder-panel">
      <div className="panel-header">
        <div>
          <span className="eyebrow">Phase 3 Skeleton</span>
          <h2>{title}</h2>
        </div>
        <StatusBadge value="queued" />
      </div>
      <p>{description}</p>
      <div className="empty-state">页面骨架已接入路由，具体表格和抽屉在后续阶段实现。</div>
    </section>
  );
}
