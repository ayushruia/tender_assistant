export interface Company {
  id: number;
  name: string;
  legal_name: string;
  gstin: string;
  pan: string;
  cin: string;
  udyam: string;
  msme_category: string;
  address: string;
  city: string;
  state: string;
  pincode: string;
  email: string;
  phone: string;
  website: string;
  employees: number | null;
  annual_turnover: Record<string, number>;
  bank_details: Record<string, string>;
  authorised_signatory: string;
  signatory_designation: string;
}

export interface CompletenessField {
  key: string;
  label: string;
  status: "present" | "missing";
  hint: string;
}

export interface Completeness {
  score: number;
  fields: CompletenessField[];
  documents: CompletenessField[];
}

export interface CompanyDocument {
  id: number;
  kind: string;
  filename: string;
  mime: string;
  size: number;
  status: string;
  notes: string;
  created_at: string;
}

export interface Fact {
  id: number;
  key: string;
  label: string;
  value: string;
  category: string;
  source: string;
  verified: boolean;
}

export interface Tender {
  id: number;
  source: string;
  external_id: string;
  title: string;
  buyer: string;
  department: string;
  state: string;
  category: string;
  closing_at: string | null;
  opening_at: string | null;
  estimated_value: number | null;
  emd: number | null;
  tender_fee: number | null;
  url: string;
  summary: string;
  status: string;
}

export interface TenderDocument {
  id: number;
  kind: string;
  filename: string;
  mime: string;
  size: number;
  pages: number;
  created_at: string;
}

export interface Requirement {
  id: number;
  code: string;
  title: string;
  description: string;
  category: string;
  mandatory: boolean;
  source_quote: string;
  page: number | null;
  status: string;
  satisfied_by: string;
  guidance: string;
}

export interface GeneratedDocument {
  id: number;
  requirement_id: number | null;
  name: string;
  kind: string;
  filename: string;
  format: string;
  status: string;
  created_at: string;
}

export interface TenderDetail extends Tender {
  documents: TenderDocument[];
  requirements: Requirement[];
  generated_documents: GeneratedDocument[];
}

export interface ImportResult {
  tender: TenderDetail;
  warning: string;
  prepared: boolean;
}

export interface ChatSession {
  id: number;
  tender_id: number | null;
  title: string;
  created_at: string;
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  meta: Record<string, unknown>;
  created_at: string;
}

export interface InsightPoint {
  label: string;
  value: string;
  detail: string;
}

export interface Insights {
  tender_id: number;
  competition: string;
  estimated_value: number | null;
  recommended_price_low: number | null;
  recommended_price_high: number | null;
  win_probability: number;
  points: InsightPoint[];
  similar_tenders: {
    id: number;
    title: string;
    buyer: string;
    estimated_value: number | null;
    closing_at: string | null;
  }[];
  note: string;
}

export interface Health {
  ok: boolean;
  app: string;
  version: string;
  commit: string;
}

export interface SystemStatus {
  version: string;
  llm_mode: "llm" | "guided";
  llm_model: string | null;
  llm_provider?: string;
  browser_scraping: boolean;
  gem_base_url: string;
  data_dir: string;
}

export interface AIProvider {
  id: string;
  label: string;
  configured: boolean;
  local: boolean;
  keyless: boolean;
  models: string[];
  docs_url: string;
  note: string;
}

export interface AISettings {
  provider: string;
  label: string;
  model: string;
  has_key: boolean;
  keyless: boolean;
  mode: "llm" | "guided";
}
