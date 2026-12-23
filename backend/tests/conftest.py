"""Test configuration: isolated SQLite DB and storage directories."""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="tenderdesk-test-")
os.environ["TENDER_DATABASE_URL"] = f"sqlite:///{_TMP}/test.sqlite3"
os.environ["TENDER_DATA_DIR"] = _TMP
os.environ["TENDER_SEED_DEMO"] = "0"

import pytest  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402


@pytest.fixture()
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
