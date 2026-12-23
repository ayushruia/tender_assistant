import { useEffect, useState } from "react";
import { api, formatCurrency } from "../api";
import type { Insights as InsightsType } from "../types";
import { Badge, Spinner } from "./ui";

export function Insights({ tenderId }: { tenderId: number }) {
  const [insights, setInsights] = useState<InsightsType | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setInsights(null);
    api
      .insights(tenderId)
      .then(setInsights)
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, [tenderId]);

  if (error) return <div className="alert red">{error}</div>;
  if (!insights) return <Spinner label="Crunching the numbers" />;

  return (
    <div className="tab-body">
      <div className="insight-hero">
        <div className="card insight-card">
          <span className="stat-label">Competition</span>
          <strong>{insights.competition}</strong>
          <span className="stat-hint">across similar bids in the workspace</span>
        </div>
        <div className="card insight-card">
          <span className="stat-label">Suggested price band</span>
          <strong>
            {formatCurrency(insights.recommended_price_low)} – {formatCurrency(insights.recommended_price_high)}
          </strong>
          <span className="stat-hint">estimated value {formatCurrency(insights.estimated_value)}</span>
        </div>
        <div className="card insight-card">
          <span className="stat-label">Win probability</span>
          <strong>{insights.win_probability}%</strong>
          <div className="meter">
            <span style={{ width: `${insights.win_probability}%` }} />
          </div>
          <span className="stat-hint">heuristic: readiness + profile + competition</span>
        </div>
      </div>

      <div className="overview-grid">
        <section className="card">
          <div className="section-head">
            <h2>What moves the needle</h2>
          </div>
          <ul className="insight-points">
            {insights.points.map((point) => (
              <li key={point.label}>
                <div>
                  <strong>{point.label}</strong>
                  <p className="muted small">{point.detail}</p>
                </div>
                <Badge tone="blue">{point.value}</Badge>
              </li>
            ))}
          </ul>
        </section>

        <section className="card">
          <div className="section-head">
            <h2>Similar tenders</h2>
            <span className="muted small">from your workspace</span>
          </div>
          {insights.similar_tenders.length === 0 ? (
            <p className="muted">No similar tenders yet. Ingest more bids to sharpen the comparison.</p>
          ) : (
            <ul className="doc-list">
              {insights.similar_tenders.map((peer) => (
                <li key={peer.id}>
                  <div>
                    <strong>{peer.title}</strong>
                    <div className="muted small">{peer.buyer || "Unknown buyer"}</div>
                  </div>
                  <span className="muted small">{formatCurrency(peer.estimated_value)}</span>
                </li>
              ))}
            </ul>
          )}
          <div className="alert amber">
            <strong>V2 preview.</strong> Real competitor prices and win rates need GeM bid-result scraping. These
            numbers are clearly-labelled heuristics from the data you have loaded so far.
          </div>
        </section>
      </div>
    </div>
  );
}
