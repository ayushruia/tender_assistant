.PHONY: install backend frontend test build browser

install:
	cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
	cd frontend && npm install

backend:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

frontend:
	cd frontend && npm run dev

test:
	cd backend && .venv/bin/python -m pytest -q

build:
	cd frontend && npm run build

browser:
	cd backend && .venv/bin/pip install -r requirements-browser.txt && .venv/bin/playwright install chromium
