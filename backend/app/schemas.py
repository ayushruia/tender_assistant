"""Pydantic request/response schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Company -----------------------------------------------------------------
class CompanyUpdate(BaseModel):
    name: str | None = None
    legal_name: str | None = None
    gstin: str | None = None
    pan: str | None = None
    cin: str | None = None
    udyam: str | None = None
    msme_category: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    pincode: str | None = None
    email: str | None = None
    phone: str | None = None
    website: str | None = None
    employees: int | None = None
    annual_turnover: dict[str, float] | None = None
    bank_details: dict[str, Any] | None = None
    authorised_signatory: str | None = None
    signatory_designation: str | None = None


class CompanyOut(ORMModel):
    id: int
    name: str
    legal_name: str
    gstin: str
    pan: str
    cin: str
    udyam: str
    msme_category: str
    address: str
    city: str
    state: str
    pincode: str
    email: str
    phone: str
    website: str
    employees: int | None
    annual_turnover: dict
    bank_details: dict
    authorised_signatory: str
    signatory_designation: str


class FactIn(BaseModel):
    key: str = Field(min_length=1, max_length=128)
    label: str = ""
    value: str = ""
    category: str = "general"
    verified: bool = False


class FactOut(ORMModel):
    id: int
    key: str
    label: str
    value: str
    category: str
    source: str
    verified: bool


class CompanyDocumentOut(ORMModel):
    id: int
    kind: str
    filename: str
    mime: str
    size: int
    status: str
    notes: str
    created_at: datetime


class CompletenessField(BaseModel):
    key: str
    label: str
    status: str  # present | missing
    hint: str = ""


class CompletenessOut(BaseModel):
    score: int
    fields: list[CompletenessField]
    documents: list[CompletenessField]


# --- Tender ------------------------------------------------------------------
class DiscoverIn(BaseModel):
    query: str = Field(min_length=2)
    source: str = "gem"
    mode: str = "auto"


class TenderDocumentOut(ORMModel):
    id: int
    kind: str
    filename: str
    mime: str
    size: int
    pages: int
    created_at: datetime


class RequirementOut(ORMModel):
    id: int
    code: str
    title: str
    description: str
    category: str
    mandatory: bool
    source_quote: str
    page: int | None
    status: str
    satisfied_by: str
    guidance: str


class GeneratedDocumentOut(ORMModel):
    id: int
    requirement_id: int | None
    name: str
    kind: str
    filename: str
    format: str
    status: str
    created_at: datetime


class TenderOut(ORMModel):
    id: int
    source: str
    external_id: str
    title: str
    buyer: str
    department: str
    state: str
    category: str
    closing_at: datetime | None
    opening_at: datetime | None
    estimated_value: float | None
    emd: float | None
    tender_fee: float | None
    url: str
    summary: str
    status: str


class TenderDetail(TenderOut):
    documents: list[TenderDocumentOut] = []
    requirements: list[RequirementOut] = []
    generated_documents: list[GeneratedDocumentOut] = []


class ImportResult(BaseModel):
    tender: TenderDetail
    warning: str = ""
    prepared: bool = False


# --- AI provider settings ----------------------------------------------------
class AISettingsIn(BaseModel):
    provider: str
    model: str = ""
    api_key: str | None = None  # None keeps the saved key, "" clears it


class AIProviderOut(BaseModel):
    id: str
    label: str
    configured: bool
    local: bool
    keyless: bool = False
    models: list[str]
    docs_url: str = ""
    note: str = ""


class AISettingsOut(BaseModel):
    provider: str
    label: str
    model: str
    has_key: bool
    keyless: bool = False
    mode: str  # llm | guided


class RequirementUpdate(BaseModel):
    status: str | None = None
    satisfied_by: str | None = None


class TenderUpdate(BaseModel):
    title: str | None = None
    buyer: str | None = None
    department: str | None = None
    category: str | None = None
    closing_at: datetime | None = None
    opening_at: datetime | None = None
    estimated_value: float | None = None
    emd: float | None = None
    tender_fee: float | None = None
    url: str | None = None
    status: str | None = None


class GeneratedUpdate(BaseModel):
    status: str | None = None


class EventOut(ORMModel):
    id: int
    kind: str
    message: str
    created_at: datetime


# --- Chat --------------------------------------------------------------------
class ChatSessionIn(BaseModel):
    tender_id: int | None = None
    title: str = "Tender assistant"


class ChatSessionOut(ORMModel):
    id: int
    tender_id: int | None
    title: str
    created_at: datetime


class ChatMessageIn(BaseModel):
    content: str = Field(min_length=1)


class ChatMessageOut(ORMModel):
    id: int
    role: str
    content: str
    meta: dict
    created_at: datetime


# --- Insights ----------------------------------------------------------------
class InsightPoint(BaseModel):
    label: str
    value: str
    detail: str = ""


class InsightsOut(BaseModel):
    tender_id: int
    competition: str
    estimated_value: float | None
    recommended_price_low: float | None
    recommended_price_high: float | None
    win_probability: int
    points: list[InsightPoint]
    similar_tenders: list[dict] = []
    note: str = ""
