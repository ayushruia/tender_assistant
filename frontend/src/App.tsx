import { useEffect, useState } from "react";
import { api } from "./api";
import { Company } from "./components/Company";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { TenderList } from "./components/TenderList";
import { TenderWorkspace } from "./components/TenderWorkspace";

type View = { name: "tenders" } | { name: "company" } | { name: "tender"; id: number };

export default function App() {
  const [view, setView] = useState<View>({ name: "tenders" });
  const [version, setVersion] = useState("");

  useEffect(() => {
    api
      .health()
      .then((health) => setVersion(health.version))
      .catch(() => undefined);
  }, []);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <button className="brand" onClick={() => setView({ name: "tenders" })}>
          <span className="brand-mark">TD</span>
          <span>
            <strong>TenderDesk</strong>
            <small>GeM submission portal</small>
          </span>
        </button>

        <nav className="nav">
          <button className={`nav-item ${view.name === "tenders" || view.name === "tender" ? "active" : ""}`} onClick={() => setView({ name: "tenders" })}>
            <span className="nav-icon">▦</span> Tenders
          </button>
          <button className={`nav-item ${view.name === "company" ? "active" : ""}`} onClick={() => setView({ name: "company" })}>
            <span className="nav-icon">⌂</span> Company
          </button>
        </nav>

        <div className="sidebar-foot">
          <div className="sidebar-note">
            <strong>Workflow</strong>
            <ol>
              <li>Find the GeM bid</li>
              <li>Ingest & analyze</li>
              <li>Generate the pack</li>
              <li>Sign & upload</li>
            </ol>
          </div>
          <p className="sidebar-version">
            TenderDesk {version ? `v${version}` : "v0.1"} · V2 insights included as preview
          </p>
        </div>
      </aside>

      <main className="main">
        <ErrorBoundary key={view.name === "tender" ? `tender-${view.id}` : view.name}>
          {view.name === "tenders" && <TenderList onOpen={(id) => setView({ name: "tender", id })} />}
          {view.name === "tender" && <TenderWorkspace tenderId={view.id} onBack={() => setView({ name: "tenders" })} />}
          {view.name === "company" && <Company onCompanySaved={() => undefined} />}
        </ErrorBoundary>
      </main>
    </div>
  );
}
