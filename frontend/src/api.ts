import type {
  AIProvider,
  AISettings,
  ChatMessage,
  ChatSession,
  Company,
  CompanyDocument,
  Completeness,
  Fact,
  GeneratedDocument,
  Health,
  Insights,
  Requirement,
  SystemStatus,
  Tender,
  TenderDetail,
} from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* keep status text */
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

function json(body: unknown): RequestInit {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

export const api = {
  // tenders
  tenders: () => request<Tender[]>("/api/tenders"),
  tender: (id: number) => request<TenderDetail>(`/api/tenders/${id}`),
  discover: (query: string, mode: string, source: string) =>
    request<{ tenders: Tender[]; warning: string }>("/api/tenders/discover", json({ query, mode, source })),
  importTender: (form: FormData) =>
    request<import("./types").ImportResult>("/api/tenders/import", { method: "POST", body: form }),
  analyze: (id: number) => request<TenderDetail>(`/api/tenders/${id}/analyze`, { method: "POST" }),
  generate: (id: number, all = false) =>
    request<GeneratedDocument[]>(`/api/tenders/${id}/generate?all=${all}`, { method: "POST" }),
  fetchDocuments: (id: number) => request<TenderDetail>(`/api/tenders/${id}/fetch-documents`, { method: "POST" }),
  uploadTenderDocuments: (id: number, files: FileList, kind = "bid_document") => {
    const form = new FormData();
    Array.from(files).forEach((file) => form.append("files", file));
    form.append("kind", kind);
    return request<TenderDetail>(`/api/tenders/${id}/documents`, { method: "POST", body: form });
  },
  updateRequirement: (id: number, payload: { status?: string; satisfied_by?: string }) =>
    request<Requirement>(`/api/tenders/requirements/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateGenerated: (id: number, status: string) =>
    request<GeneratedDocument>(`/api/tenders/generated/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    }),
  generatedDownload: (id: number) => `/api/tenders/generated/${id}/download`,
  tenderDocumentDownload: (id: number) => `/api/tenders/documents/${id}/download`,
  deleteTender: (id: number) => request<{ ok: boolean }>(`/api/tenders/${id}`, { method: "DELETE" }),

  // company
  company: () => request<Company>("/api/company"),
  updateCompany: (payload: Partial<Company>) =>
    request<Company>("/api/company", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  completeness: () => request<Completeness>("/api/company/completeness"),
  facts: () => request<Fact[]>("/api/company/facts"),
  saveFact: (payload: { key: string; label: string; value: string; category: string }) =>
    request<Fact>("/api/company/facts", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteFact: (key: string) => request<{ ok: boolean }>(`/api/company/facts/${key}`, { method: "DELETE" }),
  companyDocuments: () => request<CompanyDocument[]>("/api/company/documents"),
  uploadCompanyDocuments: (files: FileList, kind: string) => {
    const form = new FormData();
    Array.from(files).forEach((file) => form.append("files", file));
    form.append("kind", kind);
    return request<CompanyDocument[]>("/api/company/documents", { method: "POST", body: form });
  },
  deleteCompanyDocument: (id: number) =>
    request<{ ok: boolean }>(`/api/company/documents/${id}`, { method: "DELETE" }),
  companyDocumentDownload: (id: number) => `/api/company/documents/${id}/download`,

  // chat
  chatSessions: (tenderId: number) => request<ChatSession[]>(`/api/chat/sessions?tender_id=${tenderId}`),
  createChatSession: (tenderId: number) =>
    request<ChatSession>("/api/chat/sessions", json({ tender_id: tenderId, title: "Bid preparation" })),
  chatMessages: (sessionId: number) => request<ChatMessage[]>(`/api/chat/sessions/${sessionId}/messages`),
  sendChatMessage: (sessionId: number, content: string) =>
    request<ChatMessage>(`/api/chat/sessions/${sessionId}/messages`, json({ content })),

  // insights & system
  health: () => request<Health>("/api/health"),
  insights: (tenderId: number) => request<Insights>(`/api/insights/${tenderId}`),
  systemStatus: () => request<SystemStatus>("/api/system/status"),
  aiProviders: () => request<AIProvider[]>("/api/ai/providers"),
  aiSettings: () => request<AISettings>("/api/ai/settings"),
  saveAISettings: (payload: { provider: string; model?: string; api_key?: string }) =>
    request<AISettings>("/api/ai/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
};

export function normalizeTender(tender: TenderDetail): TenderDetail {
  return {
    ...tender,
    documents: tender.documents ?? [],
    requirements: tender.requirements ?? [],
    generated_documents: tender.generated_documents ?? [],
  };
}

export function formatCurrency(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `₹${value.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function statusTone(status: string): "green" | "amber" | "red" | "blue" | "gray" {
  switch (status) {
    case "satisfied":
    case "approved":
    case "signed":
    case "uploaded":
    case "analyzed":
    case "present":
      return "green";
    case "in_progress":
    case "documents_uploaded":
    case "discovered":
    case "draft":
      return "blue";
    case "pending":
      return "amber";
    case "missing":
    case "needs_documents":
      return "red";
    default:
      return "gray";
  }
}
