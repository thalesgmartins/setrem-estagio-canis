"""Shared pytest fixtures and helpers with isolated DB and media directories."""

import io
import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

_TEST_OUTPUT_ROOT = Path(__file__).resolve().parent.parent / "test_outputs"
_TEST_UPLOADS_DIR = _TEST_OUTPUT_ROOT / "uploads"
_TEST_BACKUPS_DIR = _TEST_OUTPUT_ROOT / "backups"
_TEST_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
_TEST_BACKUPS_DIR.mkdir(parents=True, exist_ok=True)

# Isolate database, uploads, backups, and OAuth BEFORE importing app modules
os.environ["TESTING"] = "1"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["UPLOAD_DIR"] = str(_TEST_UPLOADS_DIR)
os.environ["BACKUP_DIR"] = str(_TEST_BACKUPS_DIR)
os.environ["GOOGLE_CLIENT_ID"] = ""
os.environ["GOOGLE_CLIENT_SECRET"] = ""
os.environ["COOKIE_SECURE"] = "false"

from setrem_estagio_canis.database.models import Base  # noqa: E402
from setrem_estagio_canis.database.seed import seed_initial_data  # noqa: E402
from setrem_estagio_canis.database.session import SessionLocal, engine  # noqa: E402
from setrem_estagio_canis.main import app  # noqa: E402


def make_test_image(width: int = 1600, height: int = 1200) -> bytes:
    """Create a valid in-memory PNG image for upload and downscaling tests."""
    buf = io.BytesIO()
    img = Image.new("RGB", (width, height), color=(5, 172, 120))
    img.save(buf, format="PNG")
    return buf.getvalue()


def authenticated_client(
    email: str = "coordenacao@patasepelos.org.br",
    password: str = "prototipo2026",
) -> TestClient:
    """Create a TestClient authenticated via the local login endpoint."""
    client = TestClient(app)
    resp = client.post(
        "/auth/login",
        data={"email": email, "password": password},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert "access_token" in client.cookies
    return client


@pytest.fixture(autouse=True)
def reset_database() -> Generator[None, None, None]:
    """Recreate in-memory schema and seed fresh demo data before each test."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_initial_data(db)
    yield
