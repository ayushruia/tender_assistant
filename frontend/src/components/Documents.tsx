import { api, formatDate } from "../api";
import type { TenderDetail } from "../types";
import { Badge, EmptyState, StatusBadge } from "./ui";

const GENERATED_STATUSES = ["draft", "approved", "signed", "uploaded"];

export function Documents({
  tender,
  busy,
  onUpload,
  onFetch,
  onGenerate,
  onGeneratedStatus,
}: {
  tender: TenderDetail;
  busy: boolean;
  onUpload: () => void;
  onFetch: () => void;
  onGenerate: () => void;
  onGeneratedStatus: (id: number, status: string) => Promise<void>;
}) {
  return (
    <div className="tab-body">
      <section className="card">
        <div className="section-head">
          <div>
            <h2>Submission pack</h2>
            <p className="muted small">Generated DOCX files. Fill the highlighted fields, sign, then mark them signed.</p>
          </div>
          <button className="button primary" onClick={onGenerate} disabled={busy}>
            Generate / refresh
          </button>
        </div>

        {tender.generated_documents.length === 0 ? (
          <EmptyState icon="🗂️" title="No documents generated yet">
            Analyze the bid document first, then generate the pack. Cover letter, index, declarations and compliance sheets are created automatically.
          </EmptyState>
        ) : (
          <ul className="doc-list generated-list">
            {tender.generated_documents.map((document) => (
              <li key={document.id}>
                <div className="doc-main">
                  <div className="doc-icon">DOCX</div>
                  <div>
                    <strong>{document.name}</strong>
                    <div className="muted small">
                      {document.filename} · {formatDate(document.created_at)}
                    </div>
                  </div>
                </div>
                <div className="row-actions">
                  <StatusBadge status={document.status} />
                  <select
                    className="input compact"
                    value={document.status}
                    onChange={(event) => onGeneratedStatus(document.id, event.target.value)}
                  >
                    {GENERATED_STATUSES.map((status) => (
                      <option key={status} value={status}>
                        {status}
                      </option>
                    ))}
                  </select>
                  <a className="button small" href={api.generatedDownload(document.id)}>
                    Download
                  </a>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card">
        <div className="section-head">
          <div>
            <h2>Bid documents</h2>
            <p className="muted small">The source PDFs from GeM (or uploaded by you).</p>
          </div>
          <div className="row-actions">
            <button className="button" onClick={onUpload} disabled={busy}>
              Upload document
            </button>
            {tender.source === "gem" && (
              <button className="button" onClick={onFetch} disabled={busy}>
                Fetch from GeM
              </button>
            )}
          </div>
        </div>
        <ul className="doc-list">
          {tender.documents.map((document) => (
            <li key={document.id}>
              <div>
                <strong>{document.filename}</strong>
                <span className="muted small">
                  {" "}
                  · {document.kind.replaceAll("_", " ")}
                  {document.pages ? ` · ${document.pages} pages` : ""} · {(document.size / 1024).toFixed(0)} KB
                </span>
              </div>
              <div className="row-actions">
                <Badge tone="gray">{document.mime.split("/").pop()}</Badge>
                <a className="link" href={api.tenderDocumentDownload(document.id)}>
                  download
                </a>
              </div>
            </li>
          ))}
          {tender.documents.length === 0 && <li className="muted">No bid documents ingested yet.</li>}
        </ul>
      </section>
    </div>
  );
}
