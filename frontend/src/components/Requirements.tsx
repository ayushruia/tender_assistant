import { useState } from "react";
import type { Requirement } from "../types";
import { Badge, EmptyState, StatusBadge } from "./ui";

const STATUS_OPTIONS = ["missing", "pending", "in_progress", "satisfied", "waived", "not_applicable"];
const FILTERS = ["all", "missing", "in_progress", "satisfied"] as const;

export function Requirements({
  requirements,
  onUpdate,
}: {
  requirements: Requirement[];
  onUpdate: (id: number, status: string) => Promise<void>;
}) {
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>("all");
  const [expanded, setExpanded] = useState<number | null>(null);
  const [saving, setSaving] = useState<number | null>(null);

  const visible = requirements.filter((requirement) => filter === "all" || requirement.status === filter);

  return (
    <div className="tab-body">
      <div className="filter-row">
        {FILTERS.map((option) => (
          <button key={option} className={`chip ${filter === option ? "active" : ""}`} onClick={() => setFilter(option)}>
            {option.replaceAll("_", " ")}
            <span className="chip-count">
              {option === "all" ? requirements.length : requirements.filter((r) => r.status === option).length}
            </span>
          </button>
        ))}
      </div>

      {visible.length === 0 ? (
        <EmptyState icon="✅" title={`Nothing ${filter === "all" ? "here yet" : filter.replaceAll("_", " ")}`}>
          Upload and analyze the bid document to extract requirements.
        </EmptyState>
      ) : (
        <div className="requirement-list">
          {visible.map((requirement) => (
            <article key={requirement.id} className={`card requirement ${expanded === requirement.id ? "open" : ""}`}>
              <header>
                <button className="requirement-title" onClick={() => setExpanded(expanded === requirement.id ? null : requirement.id)}>
                  <span className="chevron">{expanded === requirement.id ? "▾" : "▸"}</span>
                  <strong>{requirement.title}</strong>
                </button>
                <div className="requirement-badges">
                  <Badge tone="gray">{requirement.category}</Badge>
                  {requirement.mandatory ? <Badge tone="amber">mandatory</Badge> : <Badge tone="gray">optional</Badge>}
                  <StatusBadge status={requirement.status} />
                </div>
              </header>

              {expanded === requirement.id && (
                <div className="requirement-body">
                  <p>{requirement.description || "No extra description."}</p>
                  {requirement.guidance && (
                    <div className="guidance">
                      <strong>How to handle it</strong>
                      <p>{requirement.guidance}</p>
                    </div>
                  )}
                  {requirement.source_quote && (
                    <blockquote className="source-quote">
                      “{requirement.source_quote}”{requirement.page ? <span className="muted small"> · page {requirement.page}</span> : null}
                    </blockquote>
                  )}
                  {requirement.satisfied_by && (
                    <p className="muted small">Matched by: {requirement.satisfied_by}</p>
                  )}
                  <div className="inline-form">
                    <label className="field-label" htmlFor={`status-${requirement.id}`}>
                      Status
                    </label>
                    <select
                      id={`status-${requirement.id}`}
                      className="input"
                      value={requirement.status}
                      disabled={saving === requirement.id}
                      onChange={async (event) => {
                        setSaving(requirement.id);
                        try {
                          await onUpdate(requirement.id, event.target.value);
                        } finally {
                          setSaving(null);
                        }
                      }}
                    >
                      {STATUS_OPTIONS.map((status) => (
                        <option key={status} value={status}>
                          {status.replaceAll("_", " ")}
                        </option>
                      ))}
                    </select>
                    <span className="muted small">Mark waived / not applicable only when the bid document allows it.</span>
                  </div>
                </div>
              )}
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
