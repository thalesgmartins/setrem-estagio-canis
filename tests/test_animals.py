"""Animal CRUD, photo management, public catalog, search, and adoption term tests."""

import io
from datetime import date

from fastapi.testclient import TestClient
from PIL import Image

from setrem_estagio_canis.core.config import UPLOAD_DIR
from setrem_estagio_canis.database.repository import list_animals
from setrem_estagio_canis.database.session import SessionLocal
from setrem_estagio_canis.main import app
from tests.conftest import authenticated_client, make_test_image


def test_public_adoption_catalog_without_login() -> None:
    """Public adoption catalog works without login and exposes detail modal."""
    anon = TestClient(app)

    resp = anon.get("/adocao")
    assert resp.status_code == 200
    assert "Catálogo Público de Adoção" in resp.text
    assert "Area do Voluntario" not in resp.text
    assert "Barão" in resp.text
    assert "Amora" in resp.text
    assert "Pipoca" not in resp.text

    resp_cats = anon.get("/adocao/busca?especie=Felina")
    assert resp_cats.status_code == 200
    assert "Amora" in resp_cats.text
    assert "Barão" not in resp_cats.text

    detail_resp = anon.get("/adocao/6")
    assert detail_resp.status_code == 200
    assert "Amora" in detail_resp.text


def test_animal_create_edit_foster_fk_vet_note_and_term() -> None:
    """Test creating/editing animals with foster FK, clinic notes, and term print."""
    client = authenticated_client()

    create_resp = client.post(
        "/animais",
        data={
            "name": "Caramelo",
            "species": "Canina",
            "size": "Médio",
            "temporary_home_id": "1",
            "rescue_notes": "Resgatado no centro.",
        },
        follow_redirects=False,
    )
    assert create_resp.status_code == 303
    animais_html = client.get("/animais").text
    assert "Caramelo" in animais_html
    assert "Lúcia Schmidt (Centro)" in animais_html

    # Global search finds animal
    search_resp = client.get("/busca-global?q=Caramelo")
    assert search_resp.status_code == 200
    assert "Caramelo" in search_resp.text

    # Edit animal and link to foster home #3 (Mariana Weber)
    save_resp = client.post(
        "/animais/1/editar",
        data={
            "name": "Pipoca",
            "species": "Canina",
            "breed": "Sem Raça Definida",
            "size": "Médio",
            "age_approx": "2 anos",
            "gender": "Fêmea",
            "status": "Lar Temporário",
            "temporary_home_id": "3",
            "temperament": "Muito carinhosa",
            "rescue_notes": "Recuperada da cirurgia.",
            "neutered": "on",
        },
        follow_redirects=False,
    )
    assert save_resp.status_code == 303
    updated_page = client.get("/animais/1").text
    assert "Mariana Weber" in updated_page

    # Add veterinary care visit note
    vet_resp = client.post(
        "/animais/1/atendimentos",
        data={
            "title": "Retorno clínica parceira",
            "veterinarian": "Dra. Camila",
            "notes": "Alta liberada.",
        },
        follow_redirects=False,
    )
    assert vet_resp.status_code == 303
    assert "Retorno clínica parceira" in client.get("/animais/1").text

    # Adoption term keeps official ONG crest and uses dynamic year
    term_resp = client.get("/termo-adocao/1")
    assert term_resp.status_code == 200
    assert "/static/logo.jpg" in term_resp.text
    assert str(date.today().year) in term_resp.text


def test_animal_photos_downscale_primary_switch_and_cleanup_on_delete() -> None:
    """Upload square WebP photos, switch cover, and clean disk files on delete."""
    client = authenticated_client()
    large_png = make_test_image(1600, 1200)

    upload_resp = client.post(
        "/animais/6/fotos",
        files=[
            ("fotos", ("foto1.png", large_png, "image/png")),
            ("fotos", ("foto2.png", large_png, "image/png")),
        ],
        follow_redirects=False,
    )
    assert upload_resp.status_code == 303

    with SessionLocal() as db:
        animals = list_animals(db, query="Amora")
        assert len(animals) == 1
        photos = animals[0].photos
        assert len(photos) == 2
        first_id, second_id = photos[0].id, photos[1].id
        second_filename = photos[1].filename

    anon = TestClient(app)
    media_resp = anon.get(f"/media/animais/{first_id}")
    assert media_resp.status_code == 200
    assert media_resp.headers["content-type"] == "image/webp"
    with Image.open(io.BytesIO(media_resp.content)) as resized:
        assert resized.size == (1080, 1080)

    switch_resp = client.post(
        f"/animais/6/fotos/{second_id}/principal",
        follow_redirects=False,
    )
    assert switch_resp.status_code == 303
    assert f"/media/animais/{second_id}" in anon.get("/adocao/6").text

    # Delete first photo
    del_photo = client.post(
        f"/animais/6/fotos/{first_id}/excluir",
        follow_redirects=False,
    )
    assert del_photo.status_code == 303
    assert anon.get(f"/media/animais/{first_id}").status_code == 404

    # Deleting the animal cleans up remaining photo file on disk
    second_disk_path = UPLOAD_DIR / "animals" / second_filename
    assert second_disk_path.exists()
    del_animal = client.post("/animais/6/excluir", follow_redirects=False)
    assert del_animal.status_code == 303
    assert not second_disk_path.exists()
