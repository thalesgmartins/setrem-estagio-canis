"""Authentication, Google OAuth, RBAC, profile, and healthcheck tests."""

import io
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from setrem_estagio_canis.core.security import create_access_token
from setrem_estagio_canis.database.repository import get_user_by_email
from setrem_estagio_canis.database.session import SessionLocal
from setrem_estagio_canis.main import app
from tests.conftest import authenticated_client, make_test_image


def test_healthcheck_returns_ok() -> None:
    """Verify /health confirms DB connectivity and reports app version."""
    anon = TestClient(app)
    resp = anon.get("/health")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["status"] == "ok"
    assert "version" in payload


def test_unauthenticated_root_redirects_and_login_hides_credentials() -> None:
    """Unauthenticated / redirects to /login and login HTML contains no passwords."""
    anon = TestClient(app)
    resp = anon.get("/", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/login"

    login_html = anon.get("/login").text
    assert "prototipo2026" not in login_html


def test_authenticated_login_redirects_to_root() -> None:
    """Ensure accessing /login while authenticated redirects to /."""
    client = authenticated_client()
    resp = client.get("/login", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == "/"


def test_google_oauth_new_user_pending_then_admin_approves() -> None:
    """New Google users start as pending until approved by an admin."""
    anon = TestClient(app)
    state_nonce = "test-csrf-nonce-123"
    state_jwt = create_access_token({"oauth_state": state_nonce})
    anon.cookies.set("oauth_state", state_jwt)

    fake_profile = {
        "sub": "google-sub-novo-001",
        "email": "novo.voluntario@gmail.com",
        "email_verified": True,
        "name": "João Novo",
        "picture": "https://example.com/avatar.png",
    }

    with patch(
        "setrem_estagio_canis.api.auth._exchange_google_code_for_profile",
        return_value=fake_profile,
    ):
        cb_resp = anon.get(
            f"/auth/google/callback?code=abc&state={state_nonce}",
            follow_redirects=False,
        )

    assert cb_resp.status_code == 303
    assert cb_resp.headers["location"] == "/aguardando-aprovacao"

    with SessionLocal() as db:
        pending_user = get_user_by_email(db, "novo.voluntario@gmail.com")
        assert pending_user is not None
        assert pending_user.role == "pendente"
        pending_id = pending_user.id

    admin_client = authenticated_client()
    approve_resp = admin_client.post(
        f"/admin/usuarios/{pending_id}/papel",
        data={"role": "voluntario"},
        follow_redirects=False,
    )
    assert approve_resp.status_code == 303

    dash_ok = anon.get("/")
    assert dash_ok.status_code == 200
    assert "Visão Geral" in dash_ok.text


def test_volunteer_blocked_from_admin_user_management() -> None:
    """Ensure regular volunteers cannot access or mutate admin user routes."""
    volunteer = authenticated_client(
        "lucia.voluntaria@patasepelos.org.br", "voluntario2026"
    )
    page_resp = volunteer.get("/admin/usuarios", follow_redirects=False)
    assert page_resp.status_code == 303
    assert page_resp.headers["location"] == "/"

    post_resp = volunteer.post(
        "/admin/usuarios",
        data={"nome": "Intruso", "email": "x@y.com", "role": "admin"},
        follow_redirects=False,
    )
    assert post_resp.status_code == 403


def test_profile_avatar_downscale_rejects_corrupt_image_and_serves_assets() -> None:
    """Validate avatar downscaling, rejection of invalid uploads, and static assets."""
    client = authenticated_client()

    # Corrupt file must be rejected instead of written raw to disk
    bad_resp = client.post(
        "/auth/perfil",
        data={"nome": "Coordenação", "tema": "dark"},
        files={"foto": ("evil.png", b"not-a-valid-image", "image/png")},
        follow_redirects=False,
    )
    assert bad_resp.status_code == 303
    assert "erro=" in bad_resp.headers["location"]

    # Valid image is downscaled to square <= 384 WebP
    avatar_png = make_test_image(800, 600)
    ok_resp = client.post(
        "/auth/perfil",
        data={"nome": "Thales Coordenação", "tema": "light"},
        files={"foto": ("avatar.png", avatar_png, "image/png")},
        follow_redirects=False,
    )
    assert ok_resp.status_code == 303
    assert 'class="light"' in client.get("/configuracoes").text

    avatar_resp = client.get("/auth/avatar")
    assert avatar_resp.status_code == 200
    assert avatar_resp.headers["content-type"] == "image/webp"
    with Image.open(io.BytesIO(avatar_resp.content)) as resized:
        assert resized.size == (384, 384)

    admin_users = client.get("/admin/usuarios")
    assert admin_users.status_code == 200
    assert "/auth/avatar/1" in admin_users.text
    assert client.get("/auth/avatar/1").status_code == 200

    for asset_path in [
        "/static/laika-logo.svg",
        "/static/favicon.svg",
        "/static/css/materialdesignicons.min.css",
        "/static/js/htmx.min.js",
        "/static/js/image-cropper.js",
    ]:
        assert client.get(asset_path).status_code == 200
