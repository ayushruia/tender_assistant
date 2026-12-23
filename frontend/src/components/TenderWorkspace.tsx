import { useCallback, useEffect, useRef, useState } from "react";
import { api, formatCurrency, formatDate, normalizeTender } from "../api";
import type { TenderDetail } from "../types";
import { Chat } from "./Chat";
import { Documents } from "./Documents";
import { Insights } from "./Insights";
import { Requirements } from "./Requirements";
import { Badge, Spinner, StatusBadge } from "./ui";

type Tab = "overview" | "requirements" | "documents" | "assistant" | "insights";

export function TenderWorkspace({ tenderId, onBack }: { tenderId: number; onBack: () => void }) {
  const [tender, setTender] = useState<TenderDetail | null>(null);
  const [tab, setTab] = useState<Tab>("overview");
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    try {
      setTender(normalizeTender(await api.tender(tenderId)));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, [tenderId]);

  useEffect(() => {
    load();
  }, [load]);

  const run = async (label: string, action: () => Promise<TenderDetail | void>) => {
    setBusy(label);
    setError("");
    setNotice("");
    try {
      const result = await action();
      if (result) setTender(normalizeTender(result));
      else await load();
      setNotice(`${label} finished.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy("");
    }
  };

  if (!tender) {
    return (
      <div className="view">
        <button className="link" onClick={onBack}>
          ← All tenders
        </button>
        {error ? <div className="alert red">{error}</div> : <Spinner label="Opening tender" />}
      </div>
    );
  }

  const counts = tender.requirements.reduce<Record<string, number>>((acc, requirement) => {
    acc[requirement.status] = (acc[requirement.status] ?? 0) + 1;
    return acc;
  }, {});
  const missing = (counts.missing ?? 0) + (counts.pending ?? 0);

  const tabs: { id: Tab; label: string; count?: number }[] = [
    { id: "overview", label: "Overview" },
    { id: "requirements", label: "Requirements", count: tender.requirements.length },
    { id: "documents", label: "Documents", count: tender.generated_documents.length },
    { id: "assistant", label: "Assistant" },
    { id: "insights", label: "Insights · V2" },
  ];

  return (
    <div className="view">
      <button className="link back" onClick={onBack}>
        ← All tenders
      </button>

      <header className="workspace-header">
        <div>
          <div className="workspace-meta">
            <Badge tone="blue">{tender.source.toUpperCase()}</Badge>
            <span className="bid-no">{tender.external_id || "No bid number"}</span>
            <StatusBadge status={tender.status} />
          </div>
          <h1>{tender.title || "Untitled tender"}</h1>
          <p className="muted">
            {tender.buyer || "Unknown buyer"}
            {tender.department ? ` · ${tender.department}` : ""} · closes {formatDate(tender.closing_at)}
          </p>
        </div>
        <div className="workspace-actions">
          <input
            ref={fileRef}
            type="file"
            multiple
            hidden
            onChange={(event) => {
              if (event.target.files?.length) {
                run("Upload", () => api.uploadTenderDocuments(tender.id, event.target.files!));
                event.target.value = "";
              }
            }}
          />
          <button className="button" onClick={() => fileRef.current?.click()} disabled={!!busy}>
            Upload bid document
          </button>
          {tender.source === "gem" && (
            <button className="button" onClick={() => run("GeM download", () => api.fetchDocuments(tender.id))} disabled={!!busy}>
              Fetch from GeM
            </button>
          )}
          <button className="button" onClick={() => run("Analysis", () => api.analyze(tender.id))} disabled={!!busy}>
            Analyze documents
          </button>
          <button className="button primary" onClick={() => run("Generation", async () => { await api.generate(tender.id); })} disabled={!!busy}>
            Generate pack
          </button>
        </div>
      </header>

      {busy && (
        <div className="alert blue">
          <Spinner label={busy} />
        </div>
      )}
      {notice && <div className="alert green">{notice}</div>}
      {error && <div className="alert red">{error}</div>}

      <nav className="tabs">
        {tabs.map((item) => (
          <button key={item.id} className={`tab ${tab === item.id ? "active" : ""}`} onClick={() => setTab(item.id)}>
            {item.label}
            {item.count !== undefined && <span className="tab-count">{item.count}</span>}
          </button>
        ))}
      </nav>

      {tab === "overview" && (
        <div className="tab-body">
          <div className="stat-grid">
            <div className="card stat">
              <span className="stat-label">Requirements</span>
              <strong>{tender.requirements.length}</strong>
              <span className="stat-hint">{missing} still missing</span>
            </div>
            <div className="card stat">
              <span className="stat-label">Generated documents</span>
              <strong>{tender.generated_documents.length}</strong>
              <span className="stat-hint">ready to review & sign</span>
            </div>
            <div className="card stat">
              <span className="stat-label">EMD</span>
              <strong>{formatCurrency(tender.emd)}</strong>
              <span className="stat-hint">Tender fee {formatCurrency(tender.tender_fee)}</span>
            </div>
            <div className="card stat">
              <span className="stat-label">Estimated value</span>
              <strong>{formatCurrency(tender.estimated_value)}</strong>
              <span className="stat-hint">bid closes {formatDate(tender.closing_at)}</span>
            </div>
          </div>

          <div className="overview-grid">
            <section className="card">
              <div className="section-head">
                <h2>Where the bid stands</h2>
              </div>
              <p className="summary">{tender.summary || "Analyze the bid document to extract a summary and requirements."}</p>
              <ul className="plain-list">
                <li>
                  <StatusBadge status="satisfied" /> {counts.satisfied ?? 0} requirements satisfied
                </li>
                <li>
                  <StatusBadge status="in_progress" /> {counts.in_progress ?? 0} in progress
                </li>
                <li>
                  <StatusBadge status="missing" /> {missing} missing
                </li>
              </ul>
              <p className="muted small">
                Next: review the requirements, upload anything still missing, then generate and sign the pack.
              </p>
            </section>

            <section className="card">
              <div className="section-head">
                <h2>Bid details</h2>
              </div>
              <dl className="detail-list">
                <div>
                  <dt>Bid number</dt>
                  <dd>{tender.external_id || "—"}</dd>
                </div>
                <div>
                  <dt>Buyer</dt>
                  <dd>{tender.buyer || "—"}</dd>
                </div>
                <div>
                  <dt>Department</dt>
                  <dd>{tender.department || "—"}</dd>
                </div>
                <div>
                  <dt>Category</dt>
                  <dd>{tender.category || "—"}</dd>
                </div>
                <div>
                  <dt>Closing</dt>
                  <dd>{formatDate(tender.closing_at)}</dd>
                </div>
                <div>
                  <dt>GeM link</dt>
                  <dd>
                    {tender.url ? (
                      <a className="link" href={tender.url} target="_blank" rel="noreferrer">
                        open bid page
                      </a>
                    ) : (
                      "—"
                    )}
                  </dd>
                </div>
              </dl>
            </section>
          </div>

          <section className="card">
            <div className="section-head">
              <h2>Bid documents ingested</h2>
            </div>
            <ul className="doc-list">
              {tender.documents.map((document) => (
                <li key={document.id}>
                  <div>
                    <strong>{document.filename}</strong>
                    <span className="muted small">
                      {" "}
                      · {document.pages ? `${document.pages} pages · ` : ""}
                      {(document.size / 1024).toFixed(0)} KB
                    </span>
                  </div>
                  <a className="link" href={api.tenderDocumentDownload(document.id)}>
                    download
                  </a>
                </li>
              ))}
              {tender.documents.length === 0 && (
                <li className="muted">No bid document yet. Upload the GeM bid PDF to start the analysis.</li>
              )}
            </ul>
          </section>
        </div>
      )}

      {tab === "requirements" && (
        <Requirements
          requirements={tender.requirements}
          onUpdate={async (id, status) => {
            const updated = await api.updateRequirement(id, { status });
            setTender({
              ...tender,
              requirements: tender.requirements.map((item) => (item.id === updated.id ? updated : item)),
            });
          }}
        />
      )}

      {tab === "documents" && (
        <Documents
          tender={tender}
          busy={!!busy}
          onUpload={() => fileRef.current?.click()}
          onFetch={() => run("GeM download", () => api.fetchDocuments(tender.id))}
          onGenerate={() => run("Generation", async () => { await api.generate(tender.id); })}
          onGeneratedStatus={async (id, status) => {
            await api.updateGenerated(id, status);
            await load();
          }}
        />
      )}

      {tab === "assistant" && <Chat tenderId={tender.id} />}
      {tab === "insights" && <Insights tenderId={tender.id} />}
    </div>
  );
}
