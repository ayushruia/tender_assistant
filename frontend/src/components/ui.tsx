import type { ReactNode } from "react";

export type Tone = "green" | "amber" | "red" | "blue" | "gray";

export function Badge({ children, tone = "gray" }: { children: ReactNode; tone?: Tone }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export function StatusBadge({ status }: { status: string }) {
  const tone =
    status === "present" || ["satisfied", "approved", "signed", "uploaded"].includes(status)
      ? "green"
      : ["missing", "needs_documents"].includes(status)
        ? "red"
        : ["pending"].includes(status)
          ? "amber"
          : ["in_progress", "analyzed", "documents_uploaded", "discovered", "draft"].includes(status)
            ? "blue"
            : "gray";
  return <Badge tone={tone}>{status.replaceAll("_", " ")}</Badge>;
}

export function Spinner({ label }: { label?: string }) {
  return (
    <span className="spinner-wrap">
      <span className="spinner" /> {label}
    </span>
  );
}

export function EmptyState({
  icon,
  title,
  children,
  action,
}: {
  icon?: string;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      {icon && <div className="empty-icon">{icon}</div>}
      <h3>{title}</h3>
      {children && <div className="empty-body">{children}</div>}
      {action}
    </div>
  );
}

export function ScoreRing({ score, label }: { score: number; label?: string }) {
  const radius = 42;
  const circumference = 2 * Math.PI * radius;
  const dash = (score / 100) * circumference;
  const tone = score >= 80 ? "var(--green)" : score >= 45 ? "var(--amber)" : "var(--red)";
  return (
    <div className="ring">
      <svg viewBox="0 0 100 100" width="104" height="104">
        <circle cx="50" cy="50" r={radius} className="ring-track" />
        <circle
          cx="50"
          cy="50"
          r={radius}
          className="ring-value"
          style={{ stroke: tone, strokeDasharray: `${dash} ${circumference}` }}
        />
      </svg>
      <div className="ring-label">
        <strong>{score}%</strong>
        {label && <span>{label}</span>}
      </div>
    </div>
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}
