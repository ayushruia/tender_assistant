# TenderDesk

A tender submission portal for Indian government procurement (starting with GeM). It keeps everything about your company in one place, ingests a tender's documents, extracts every requirement, and prepares the bid submission pack for you.

The portal also contains a guided assistant in the spirit of opencode: it explains the bid documents, tells you what to fill where, and keeps asking for the documents and details it still needs.

```
 Tender discovery ──▶ document ingestion ──▶ requirement extraction ──▶ pack generation ──▶ sign & upload
 (GeM browser search)   (PDF / DOCX / TXT)     (LLM or heuristics)         (DOCX + Markdown)    (on GeM)
        │                      │                       │                        │
        └────────────── company profile & documents (SQLite) ◀─────────────────┘
                                  │
                          assistant (chat + tools)
```

## What's inside

| Area | Capability |
| --- | --- |
| Discovery | Search GeM by bid number, title or keywords through a real browser (Playwright), an HTTP adapter, or manual entry |
| Import | Create a tender from a **URL** (GeM bid page, PDF link, any tender page), **uploaded documents** (PDF/DOCX/TXT) or **pasted text**, then analyze and prepare the pack in one step |
| Ingestion | Upload the bid PDF/DOCX/TXT; text is extracted page-aware (pypdf, python-docx) |
| Analysis | LLM extraction when configured, otherwise a heuristic rule engine; detects requirements, EMD, tender fee, closing date, annexures |
| Company vault | Firm details, turnover by year, bank details, reusable facts, document uploads, completeness score |
| Matching | Each requirement is matched against company documents/facts and generated forms; statuses missing / in progress / satisfied / waived |
| Pack generation | Cover letter, submission index, technical compliance, price worksheet, declaration, MSE/EMD exemption, company profile - as Markdown and DOCX with highlighted `NEEDS INPUT` placeholders |
| Assistant | Chat with tools over the tender + company data; guided deterministic advisor when no LLM key is set |
| Insights (V2 preview) | Competition estimate, suggested price band, win-probability heuristic, similar tenders, readiness analysis |

## Quick start

Requirements: Python 3.11+, Node 18+.

```bash
# backend
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000

# frontend (second terminal)
cd frontend
npm install
npm run dev            # http://localhost:5173
```

On first start the backend seeds a demo workspace (a fictional company, a GeM bid document and a few peer tenders) so every screen has data. Disable with `TENDER_SEED_DEMO=0`. Data lives in `backend/data/` (SQLite + uploads) and is gitignored.

Production-style single server:

```bash
cd frontend && npm run build      # writes frontend/dist
cd ../backend && .venv/bin/uvicorn app.main:app --port 8000
# FastAPI serves the built SPA at http://localhost:8000
```

## Windows executable

Build a single-file `TenderDesk.exe` that starts the portal and opens your default browser:

```powershell
cd frontend; npm ci; npm run build; cd ..
pip install -r backend/requirements.txt -r backend/requirements-browser.txt pyinstaller
pyinstaller packaging/windows/tenderdesk.spec --noconfirm
```

The executable is `dist\TenderDesk.exe` with the version embedded in its Windows file properties and in the portal sidebar. On first launch it seeds the demo workspace, stores data in `%LOCALAPPDATA%\TenderDesk\data` (logs in `%LOCALAPPDATA%\TenderDesk\logs`), listens on `http://127.0.0.1:8765` (or the next free port) and opens the browser. Flags: `--no-browser`, `--port`, `--host`.

- Browser scraping in the packaged app uses your installed Chrome via Playwright (`GEM_BROWSER_CHANNEL=chrome` is the default on Windows); without Chrome, discovery falls back to manual entry.
- The exe is unsigned, so Windows SmartScreen may ask for confirmation on first run.
- `.github/workflows/windows-build.yml` builds the executable on every pushed commit and publishes a GitHub Release for it:
  - **Version:** `<VERSION>-build.<commit-count>.g<short-sha>`, e.g. `0.1.0-build.4.gc622ad7`, from the root `VERSION` (base SemVer) plus git history. It is deterministic per commit; bump `VERSION` to change the base version.
  - **Tag & title:** `v<version>` and `TenderDesk <version>`, with release notes linking the commit, build number and version.
  - **Release assets:** `TenderDesk-<version>-windows-x64.exe` and its `.sha256` checksum (also kept as a workflow artifact).
  - Re-running the workflow for the same commit updates the existing release and overwrites the assets instead of creating duplicates. The workflow grants itself `contents: write` to publish releases.

## GeM discovery and browser scraping

GeM's bid listing (`https://bidplus.gem.gov.in/all-bids`) sits behind a Radware JavaScript bot challenge: plain HTTP clients get a challenge page, not results. TenderDesk therefore drives a real browser on your laptop and captures the site's own `/all-bids-data` JSON response after typing the query. The adapter was written against the live page (search input `#searchBid`, CSRF field `csrf_bd_gem_nk`, JSON docs with `b_bid_number`, `final_end_date_sort`, buyer/department names and a bid document id).

Install the browser option:

```bash
cd backend
.venv/bin/pip install -r requirements-browser.txt
# use a browser you already have:
export GEM_BROWSER_CHANNEL=chrome          # Google Chrome
# or: export GEM_BROWSER_EXECUTABLE=/usr/bin/chromium
# or attach to a running Chrome:
# export GEM_BROWSER_CDP_URL=http://127.0.0.1:9222
# or let Playwright manage it:
# .venv/bin/playwright install chromium
```

Useful flags:

- `GEM_BROWSER_HEADLESS=0` shows the window (solve a CAPTCHA once if GeM asks).
- `GEM_BROWSER_PROFILE_DIR` points at a persistent browser profile (default `backend/data/browser_profile`), so GeM's challenge cookie is reused between searches instead of being solved every time.
- `GEM_BROWSER_CDP_URL` reuses an already-open Chrome, including your GeM login.
- `GEM_BROWSER_CHANNEL=chrome` uses your installed Chrome; otherwise Playwright's Chromium is used (`playwright install chromium`).
- If the browser cannot run, choose **Manual entry**, then upload the bid PDF in the tender workspace. Everything after that (analysis, matching, generation, assistant) works offline.

Verified flow: browser search returns live GeM bids (`GEM/2026/B/...`), the bid PDF is downloaded through the same session (`GeM-Bidding-<id>.pdf`), text is extracted, requirements are generated, and the submission pack is produced. GeM occasionally interposes a CAPTCHA on the document endpoint; a headed run solves it once and the persistent profile keeps the cookie.

The HTTP adapter (`mode=http`) is kept as a fast path for networks where GeM serves the listing directly; it will usually report the bot-challenge error and fall back to manual.

## Importing a tender

On the Tenders page, **Import a tender source** accepts any combination of:

- a **URL** – GeM bid links go through the browser session; other URLs are fetched over HTTP and any linked PDFs are followed;
- one or more **documents** (PDF, DOCX, TXT, MD, CSV, JSON, XML, HTML);
- **pasted tender text**.

With **Prepare documents automatically** enabled, TenderDesk creates the tender, ingests the sources, extracts requirements, matches them against your company profile and generates the submission pack in one step. The same flow is available at `POST /api/tenders/import` (multipart: `url`, `title`, `text`, `files[]`, `auto_prepare`).

## Assistant modes

The assistant works in two modes and can be tied to multiple free providers, similar to opencode:

| Mode | When | Behaviour |
| --- | --- | --- |
| LLM | any provider is selected (keyless or with a key) | OpenAI-compatible chat with tools: tender overview, requirements, company gaps, bid-document search, generate pack, **update company fields/facts and requirement statuses** |
| Guided | no provider selected | Deterministic advisor that reads the workspace, answers about missing documents, profile gaps, EMD/MSE, pricing and status - and saves details you state (GSTIN, PAN, Udyam, email, phone) |

**Free providers that need no API key** (pick one in *Assistant → AI settings* and start chatting immediately):

| Provider | Free models | Notes |
| --- | --- | --- |
| **OVHcloud AI Endpoints** (`ovh`) | `DeepSeek-V4.1-Flash-1017`, `Qwen3.5-397B-A17B`, Llama 3.3 70B, Mistral Small 3.2, gpt-oss-120b | Anonymous tier, ~2 req/min per model per IP |
| **Kilo Gateway** (`kilo`) | `kilo-auto/free`, Solar Mini 4.5, Nemotron 3.5/3 Ultra, Intellect-4, Toolcall | Anonymous free routes, ~200 req/hour per IP, tool calling |
| **GrexLabs** (`grexlabs`) | `auto:free`, `deepseek/deepseek-v4:free`, DeepSeek R2, GLM-5.3, Kimi K4 | Keyless `:free` routes, shared capacity |
| **BlockRun** (`blockrun`) | `nvidia/nemotron-3.5-lightning`, Nemotron Ultra/Super, Laguna XS, MiniMax M3.1 | No key for free models, ~10 req/min per IP |
| **Pollinations** (`pollinations`) | `openai-fast` | Legacy keyless endpoint, 1 reply / 45 s per network; optional key lifts limits |
| **OpenCode Zen** (`opencode`) | `deepseek-v4.1-flash-free`, MiMo-V2.6-Flash, Nemotron 3.5, Muse Ember, Flint | Promo free routes; limits can be hit quickly |
| **AI Horde** (`aihorde`) | Llama 3.2 3B, Qwen3.8-Flash, Qwen4 35B, Devstral | Public anonymous key `0000000000`; volunteer queue, slow, text replies |
| **Ollama** (`ollama`) | your local models | Runs on your machine, private |

**Free-tier providers with an API key:** **OpenRouter** (free `:free` models including DeepSeek R1), **Groq**, **Google Gemini**, **Mistral**, **Cerebras**, **Together AI**, **Hugging Face**, **DeepSeek** (official `deepseek-chat` / `deepseek-reasoner`) and any **OpenAI-compatible** endpoint.

Configure them in the portal: *Assistant → AI settings* → pick provider (the dropdown groups keyless and key-based providers), model and - only when needed - paste a key. Keyless providers run without a key and accept an optional key (e.g. Pollinations or AI Horde) to lift limits. The selection and key are stored locally in your TenderDesk database (`ai_provider`, `ai_model`, `ai_api_key` settings), never sent anywhere except the provider you choose. Switching providers clears the previous provider's key. You can also use environment variables:

```bash
# optional keys for keyless providers
POLLINATIONS_API_KEY=...  OPENCODE_API_KEY=...  AIHORDE_API_KEY=...
# free-tier providers
OPENROUTER_API_KEY=...   GROQ_API_KEY=...      GEMINI_API_KEY=...
MISTRAL_API_KEY=...      CEREBRAS_API_KEY=...   TOGETHER_API_KEY=...
HF_TOKEN=...             DEEPSEEK_API_KEY=...
OLLAMA_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=... LLM_BASE_URL=... LLM_MODEL=...   # custom endpoint
```

> Free public endpoints are shared, rate-limited and may log prompts - don't send confidential company documents through them. For private use, point the assistant at a local **Ollama** model. If a free provider is rate-limited the assistant automatically falls back to guided mode for that reply.

## Repository layout

```
VERSION               base SemVer for releases (used by the Windows workflow)
packaging/windows/    PyInstaller spec, entry point, build metadata / version resource
backend/
  app/
    main.py            FastAPI app + SPA serving
    models.py          SQLAlchemy models (company, tender, requirements, docs, chat)
    seed.py            demo workspace
    api/               tenders, company, chat, insights, system routers
    services/
      extract.py       text extraction + heuristic requirement rules
      checklist.py     requirement ↔ company matching
      generator.py     Jinja templates → Markdown + DOCX
      chat_agent.py    assistant (LLM tools + guided fallback)
      insights.py      V2 heuristics
      discovery/       GeM browser scraper, HTTP adapter
    templates/         submission document templates (.md.j2)
  tests/               pytest suite (8 tests)
frontend/
  src/components/      TenderList, TenderWorkspace, Requirements, Documents, Chat, Company, Insights
  src/api.ts           typed API client
```

## API sketch

```
GET    /api/system/status
GET    /api/company                    PUT  /api/company
GET    /api/company/completeness
GET    /api/company/facts              PUT  /api/company/facts
GET    /api/company/documents          POST /api/company/documents
POST   /api/tenders/discover           {query, source, mode}
POST   /api/tenders/import             (multipart: url, title, text, files[], auto_prepare)
GET    /api/tenders                   GET  /api/tenders/{id}
POST   /api/tenders/{id}/documents     (multipart upload)
POST   /api/tenders/{id}/fetch-documents   (GeM browser download)
POST   /api/tenders/{id}/analyze
POST   /api/tenders/{id}/generate
PATCH  /api/tenders/requirements/{id}   PATCH /api/tenders/generated/{id}
GET    /api/tenders/generated/{id}/download
POST   /api/chat/sessions             POST /api/chat/sessions/{id}/messages
GET    /api/insights/{tender_id}
```

Interactive API docs: `http://localhost:8000/docs`.

## Tests

```bash
cd backend && .venv/bin/python -m pytest -q     # 17 passed
```

The suite covers heuristic extraction (requirements, amounts, dates, re-analysis), checklist matching, DOCX/Markdown generation, guided chat and API smoke tests, using an isolated temporary SQLite database.

## V2 roadmap

The Insights tab already ships a **clearly-labelled preview**: suggested price band (88–96% of estimated value), competition estimate from similar bids in the workspace, win-probability heuristic and peer comparison. To turn it into the real V2:

1. **Bid-result scraping** - GeM publishes bid/RA results and awarded prices. Ingest them to compute actual award-price distributions per category, buyer and quarter.
2. **Competitor analysis** - identify frequent winners per category, their price bands and disqualification patterns (technical vs price).
3. **Tender selection** - score each scraped tender by expected competition, your eligibility match and historical win rate; surface "low competition, high probability" opportunities.
4. **Pricing model** - L1-aware price suggestion using historical awards, your margin floor and EMD/fee costs.
5. **Corrigenda tracking** - watch GeM for corrigenda and re-run the analysis when a bid changes.

The current data model already separates tenders, requirements, documents and generated packs, so these feed in without schema rewrites.

## Limitations & notes

- The portal prepares and checks documents; it does not submit on GeM for you. You sign and upload the final files.
- GeM markup and bot protection change frequently - the browser adapter uses the site's own JSON API, which is more stable than HTML scraping, but selectors may still need updates.
- Heuristic extraction is a starting point: review every requirement and quote against the bid document. Configure an LLM for better extraction.
- `NEEDS INPUT` placeholders in generated DOCX files are highlighted in yellow; fill them before signing.
- Amounts/dates are parsed from the bid text and can be wrong if the document is scanned (no OCR). Upload a text-based PDF or run OCR on scanned documents first.
