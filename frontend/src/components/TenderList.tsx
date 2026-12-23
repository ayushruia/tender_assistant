import { useEffect, useRef, useState } from "react";
import { api, formatCurrency, formatDate } from "../api";
import type { SystemStatus, Tender } from "../types";
import { Badge, EmptyState, Spinner } from "./ui";

const MODES = [
  { value: "auto", label: "Auto (browser first)" },
  { value: "browser", label: "Browser scrape (GeM)" },
  { value: "http", label: "HTTP scrape (GeM)" },
  { value: "manual", label: "Manual entry" },
];

export function TenderList({ onOpen }: { onOpen: (id: number) => void }) {
  const [tenders, setTenders] = useState<Tender[]>([]);
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState("auto");
  const [loading, setLoading] = useState(true);
  const [discovering, setDiscovering] = useState(false);
  const [warning, setWarning] = useState("");
  const [error, setError] = useState("");
  const [importUrl, setImportUrl] = useState("");
  const [importTitle, setImportTitle] = useState("");
  const [importText, setImportText] = useState("");
  const [importFiles, setImportFiles] = useState<FileList | null>(null);
  const [autoPrepare, setAutoPrepare] = useState(true);
  const [importing, setImporting] = useState(false);
  const [importWarning, setImportWarning] = useState("");
  const importFileRef = useRef<HTMLInputElement>(null);

  const refresh = async () => {
    try {
      setTenders(await api.tenders());
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refresh();
    api.systemStatus().then(setStatus).catch(() => undefined);
  }, []);

  const discover = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!query.trim()) return;
    setDiscovering(true);
    setWarning("");
    setError("");
    try {
      const result = await api.discover(query.trim(), mode, mode === "manual" ? "manual" : "gem");
      setWarning(result.warning || "");
      await refresh();
      if (result.tenders.length === 1) {
        onOpen(result.tenders[0].id);
      }
      setQuery("");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setDiscovering(false);
    }
  };

  const importSource = async (event: React.FormEvent) => {
    event.preventDefault();
    const form = new FormData();
    if (importUrl.trim()) form.append("url", importUrl.trim());
    if (importTitle.trim()) form.append("title", importTitle.trim());
    if (importText.trim()) form.append("text", importText);
    if (importFiles) Array.from(importFiles).forEach((file) => form.append("files", file));
    form.append("auto_prepare", String(autoPrepare));

    setImporting(true);
    setImportWarning("");
    setError("");
    try {
      const result = await api.importTender(form);
      setImportUrl("");
      setImportTitle("");
      setImportText("");
      setImportFiles(null);
      if (importFileRef.current) importFileRef.current.value = "";
      setImportWarning(result.warning || "");
      await refresh();
      onOpen(result.tender.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setImporting(false);
    }
  };

  const hasImportSource = Boolean(importUrl.trim() || importText.trim() || importFiles?.length);

  return (
    <div className="view">
      <header className="view-header">
        <div>
          <p className="eyebrow">Workspace</p>
          <h1>Tenders</h1>
          <p className="muted">
            Find a GeM bid, ingest its documents and prepare the submission pack for your company.
          </p>
        </div>
        {status && (
          <div className="header-chips">
            <Badge tone={status.browser_scraping ? "green" : "amber"}>
              {status.browser_scraping ? "Browser scraping ready" : "Browser scraping off"}
            </Badge>
            <Badge tone="blue">{status.llm_mode === "llm" ? `Assistant · ${status.llm_model}` : "Assistant · guided"}</Badge>
          </div>
        )}
      </header>

      <section className="card discover-card">
        <div className="section-head">
          <h2>Find a tender</h2>
          <span className="muted small">GeM bid number, title or keywords</span>
        </div>
        <form className="discover-form" onSubmit={discover}>
          <input
            className="input grow"
            placeholder="e.g. GEM/2026/B/8123456 or “laptop supply”"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          <select className="input" value={mode} onChange={(event) => setMode(event.target.value)}>
            {MODES.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
          <button className="button primary" disabled={discovering || !query.trim()}>
            {discovering ? <Spinner label="Searching" /> : "Search & add"}
          </button>
        </form>
        {mode !== "manual" && (
          <p className="hint">
            GeM blocks plain HTTP clients, so the browser scraper drives Chrome/Chromium on this laptop via
            Playwright. If discovery fails you can still add the tender and upload the bid document manually.
          </p>
        )}
        {warning && <div className="alert amber">{warning}</div>}
        {error && <div className="alert red">{error}</div>}
      </section>

      <section className="card discover-card">
        <div className="section-head">
          <div>
            <h2>Import a tender source</h2>
            <p className="muted small">
              Turn a link, bid document or pasted text into a prepared tender: we ingest it, extract the
              requirements and generate the pack.
            </p>
          </div>
        </div>
        <form className="import-form" onSubmit={importSource}>
          <div className="import-row">
            <input
              className="input grow"
              placeholder="https://bidplus.gem.gov.in/... or any tender / bid document URL"
              value={importUrl}
              onChange={(event) => setImportUrl(event.target.value)}
            />
            <input
              className="input"
              placeholder="Optional title"
              value={importTitle}
              onChange={(event) => setImportTitle(event.target.value)}
            />
          </div>
          <div className="import-row">
            <input
              ref={importFileRef}
              type="file"
              multiple
              accept=".pdf,.doc,.docx,.txt,.md,.csv,.json,.xml,.html"
              onChange={(event) => setImportFiles(event.target.files)}
            />
            <label className="checkbox">
              <input type="checkbox" checked={autoPrepare} onChange={(event) => setAutoPrepare(event.target.checked)} />
              Prepare documents automatically
            </label>
            <button className="button primary" disabled={importing || !hasImportSource}>
              {importing ? <Spinner label="Preparing" /> : "Prepare from source"}
            </button>
          </div>
          <textarea
            className="input"
            rows={3}
            placeholder="…or paste the tender clauses, eligibility text or notice here"
            value={importText}
            onChange={(event) => setImportText(event.target.value)}
          />
        </form>
        {importWarning && <div className="alert amber">{importWarning}</div>}
      </section>

      <div className="list-head">
        <h2>Your tenders</h2>
        <span className="muted small">{tenders.length} in the workspace</span>
      </div>

      {loading ? (
        <div className="card">
          <Spinner label="Loading tenders" />
        </div>
      ) : tenders.length === 0 ? (
        <EmptyState icon="📄" title="No tenders yet">
          Search GeM above, or add a bid manually, to start preparing a submission.
        </EmptyState>
      ) : (
        <div className="tender-grid">
          {tenders.map((tender) => (
            <button key={tender.id} className="card tender-card" onClick={() => onOpen(tender.id)}>
              <div className="tender-card-top">
                <Badge tone={tender.source === "gem" ? "blue" : "gray"}>{tender.source.toUpperCase()}</Badge>
                <Badge tone={tender.status === "closed" ? "gray" : tender.status === "needs_documents" ? "red" : "green"}>
                  {tender.status.replaceAll("_", " ")}
                </Badge>
              </div>
              <h3>{tender.title || tender.external_id || "Untitled tender"}</h3>
              <p className="bid-no">{tender.external_id || "No bid number"}</p>
              <dl className="mini-facts">
                <div>
                  <dt>Buyer</dt>
                  <dd>{tender.buyer || "Unknown"}</dd>
                </div>
                <div>
                  <dt>Closes</dt>
                  <dd>{formatDate(tender.closing_at)}</dd>
                </div>
                <div>
                  <dt>EMD</dt>
                  <dd>{formatCurrency(tender.emd)}</dd>
                </div>
              </dl>
              <span className="card-cta">Open workspace →</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
