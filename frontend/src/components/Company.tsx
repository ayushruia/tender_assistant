import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { Company as CompanyType, CompanyDocument, Completeness, Fact } from "../types";
import { Badge, Field, ScoreRing, Spinner, StatusBadge } from "./ui";

const DOC_KINDS = [
  "gst_certificate",
  "pan_card",
  "udyam_certificate",
  "turnover_certificate",
  "experience_letters",
  "iso_certificate",
  "oem_authorization",
  "bis_license",
  "bank_details",
  "startup_certificate",
  "other",
];

const FIELDS: { key: keyof CompanyType; label: string; hint?: string }[] = [
  { key: "name", label: "Trade name" },
  { key: "legal_name", label: "Legal name", hint: "As on GST / PAN" },
  { key: "gstin", label: "GSTIN" },
  { key: "pan", label: "PAN" },
  { key: "cin", label: "CIN" },
  { key: "udyam", label: "Udyam / MSME registration" },
  { key: "msme_category", label: "MSME category", hint: "Micro / Small / Medium" },
  { key: "address", label: "Registered address" },
  { key: "city", label: "City" },
  { key: "state", label: "State" },
  { key: "pincode", label: "PIN code" },
  { key: "email", label: "Bid contact email" },
  { key: "phone", label: "Phone" },
  { key: "website", label: "Website" },
  { key: "authorised_signatory", label: "Authorised signatory" },
  { key: "signatory_designation", label: "Signatory designation" },
];

export function Company({ onCompanySaved }: { onCompanySaved: () => void }) {
  const [company, setCompany] = useState<CompanyType | null>(null);
  const [completeness, setCompleteness] = useState<Completeness | null>(null);
  const [facts, setFacts] = useState<Fact[]>([]);
  const [documents, setDocuments] = useState<CompanyDocument[]>([]);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [docKind, setDocKind] = useState("gst_certificate");
  const [factDraft, setFactDraft] = useState({ key: "", label: "", value: "", category: "general" });
  const [turnoverYear, setTurnoverYear] = useState("");
  const [turnoverValue, setTurnoverValue] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const load = async () => {
    try {
      const [companyData, completenessData, factData, documentData] = await Promise.all([
        api.company(),
        api.completeness(),
        api.facts(),
        api.companyDocuments(),
      ]);
      setCompany(companyData);
      setCompleteness(completenessData);
      setFacts(factData);
      setDocuments(documentData);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const save = async () => {
    if (!company) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const updated = await api.updateCompany(company);
      setCompany(updated);
      setCompleteness(await api.completeness());
      setNotice("Company profile saved.");
      onCompanySaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  const addTurnover = async () => {
    if (!company || !turnoverYear || !turnoverValue) return;
    const next = { ...company.annual_turnover, [turnoverYear]: Number(turnoverValue) };
    setCompany({ ...company, annual_turnover: next });
    setTurnoverYear("");
    setTurnoverValue("");
  };

  const removeTurnover = (year: string) => {
    if (!company) return;
    const next = { ...company.annual_turnover };
    delete next[year];
    setCompany({ ...company, annual_turnover: next });
  };

  const addFact = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!factDraft.key.trim()) return;
    try {
      await api.saveFact({ ...factDraft, key: factDraft.key.trim().replace(/\s+/g, "_").toLowerCase() });
      setFactDraft({ key: "", label: "", value: "", category: "general" });
      setFacts(await api.facts());
      setCompleteness(await api.completeness());
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const uploadDocuments = async (files: FileList | null) => {
    if (!files || !files.length) return;
    try {
      await api.uploadCompanyDocuments(files, docKind);
      setDocuments(await api.companyDocuments());
      setCompleteness(await api.completeness());
      if (fileRef.current) fileRef.current.value = "";
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const removeDocument = async (id: number) => {
    await api.deleteCompanyDocument(id);
    setDocuments(await api.companyDocuments());
    setCompleteness(await api.completeness());
  };

  if (!company || !completeness) {
    return (
      <div className="view">
        {error ? <div className="alert red">{error}</div> : <Spinner label="Loading company profile" />}
      </div>
    );
  }

  return (
    <div className="view">
      <header className="view-header">
        <div>
          <p className="eyebrow">Bidder profile</p>
          <h1>Company</h1>
          <p className="muted">
            Everything here feeds the generated documents and the assistant's checklist.
          </p>
        </div>
        <button className="button primary" onClick={save} disabled={saving}>
          {saving ? "Saving…" : "Save profile"}
        </button>
      </header>

      {notice && <div className="alert green">{notice}</div>}
      {error && <div className="alert red">{error}</div>}

      <div className="company-layout">
        <section className="card completeness-card">
          <ScoreRing score={completeness.score} label="profile ready" />
          <div className="completeness-lists">
            <h3>Missing details</h3>
            {completeness.fields.filter((field) => field.status === "missing").length === 0 ? (
              <p className="muted small">All core fields are filled.</p>
            ) : (
              <ul className="plain-list">
                {completeness.fields
                  .filter((field) => field.status === "missing")
                  .map((field) => (
                    <li key={field.key}>
                      <Badge tone="amber">{field.label}</Badge>
                    </li>
                  ))}
              </ul>
            )}
            <h3>Missing documents</h3>
            {completeness.documents.filter((doc) => doc.status === "missing").length === 0 ? (
              <p className="muted small">All recommended documents are on file.</p>
            ) : (
              <ul className="plain-list">
                {completeness.documents
                  .filter((doc) => doc.status === "missing")
                  .map((doc) => (
                    <li key={doc.key}>
                      <Badge tone="red">{doc.label}</Badge>
                    </li>
                  ))}
              </ul>
            )}
          </div>
        </section>

        <section className="card">
          <div className="section-head">
            <h2>Firm details</h2>
          </div>
          <div className="form-grid">
            {FIELDS.map((field) => (
              <Field key={field.key} label={field.label} hint={field.hint}>
                <input
                  className="input"
                  value={(company[field.key] as string) ?? ""}
                  onChange={(event) => setCompany({ ...company, [field.key]: event.target.value })}
                />
              </Field>
            ))}
          </div>
        </section>

        <section className="card">
          <div className="section-head">
            <h2>Annual turnover</h2>
            <span className="muted small">Used for turnover eligibility & CA certificates</span>
          </div>
          <table className="table">
            <thead>
              <tr>
                <th>Financial year</th>
                <th>Turnover (₹)</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {Object.entries(company.annual_turnover).map(([year, value]) => (
                <tr key={year}>
                  <td>{year}</td>
                  <td>{value.toLocaleString("en-IN")}</td>
                  <td>
                    <button className="link danger" onClick={() => removeTurnover(year)}>
                      remove
                    </button>
                  </td>
                </tr>
              ))}
              {Object.keys(company.annual_turnover).length === 0 && (
                <tr>
                  <td colSpan={3} className="muted">
                    No turnover recorded yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
          <div className="inline-form">
            <input className="input" placeholder="2025-26" value={turnoverYear} onChange={(e) => setTurnoverYear(e.target.value)} />
            <input className="input" placeholder="Turnover in ₹" type="number" value={turnoverValue} onChange={(e) => setTurnoverValue(e.target.value)} />
            <button className="button" onClick={addTurnover} disabled={!turnoverYear || !turnoverValue}>
              Add year
            </button>
          </div>
        </section>

        <section className="card">
          <div className="section-head">
            <h2>Documents</h2>
            <span className="muted small">GST, PAN, Udyam, experience letters, ISO…</span>
          </div>
          <div className="upload-row">
            <select className="input" value={docKind} onChange={(e) => setDocKind(e.target.value)}>
              {DOC_KINDS.map((kind) => (
                <option key={kind} value={kind}>
                  {kind.replaceAll("_", " ")}
                </option>
              ))}
            </select>
            <input ref={fileRef} type="file" multiple onChange={(e) => uploadDocuments(e.target.files)} />
          </div>
          <ul className="doc-list">
            {documents.map((doc) => (
              <li key={doc.id}>
                <div>
                  <strong>{doc.filename}</strong>
                  <span className="muted small">
                    {" "}
                    · {doc.kind.replaceAll("_", " ")} · {(doc.size / 1024).toFixed(0)} KB
                  </span>
                </div>
                <div className="row-actions">
                  <StatusBadge status={doc.status} />
                  <a className="link" href={api.companyDocumentDownload(doc.id)}>
                    download
                  </a>
                  <button className="link danger" onClick={() => removeDocument(doc.id)}>
                    delete
                  </button>
                </div>
              </li>
            ))}
            {documents.length === 0 && <li className="muted">No company documents uploaded yet.</li>}
          </ul>
        </section>

        <section className="card">
          <div className="section-head">
            <h2>Reusable facts</h2>
            <span className="muted small">ISO certs, bank details, experience, OEM status…</span>
          </div>
          <ul className="doc-list">
            {facts.map((fact) => (
              <li key={fact.id}>
                <div>
                  <strong>{fact.label || fact.key}</strong>
                  <div className="muted small">{fact.value || "No value yet"}</div>
                </div>
                <div className="row-actions">
                  <Badge tone="gray">{fact.category}</Badge>
                  <button
                    className="link danger"
                    onClick={async () => {
                      await api.deleteFact(fact.key);
                      setFacts(await api.facts());
                    }}
                  >
                    delete
                  </button>
                </div>
              </li>
            ))}
            {facts.length === 0 && <li className="muted">No extra facts recorded.</li>}
          </ul>
          <form className="fact-form" onSubmit={addFact}>
            <input className="input" placeholder="key (e.g. iso_9001)" value={factDraft.key} onChange={(e) => setFactDraft({ ...factDraft, key: e.target.value })} />
            <input className="input" placeholder="Label" value={factDraft.label} onChange={(e) => setFactDraft({ ...factDraft, label: e.target.value })} />
            <input className="input grow" placeholder="Value" value={factDraft.value} onChange={(e) => setFactDraft({ ...factDraft, value: e.target.value })} />
            <button className="button" disabled={!factDraft.key.trim()}>
              Add fact
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}
