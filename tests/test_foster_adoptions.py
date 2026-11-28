"""Foster home CRUD, FK synchronization, and adoption lifecycle tests."""

from setrem_estagio_canis.database.repository import get_animal_by_id, list_adoptions
from setrem_estagio_canis.database.session import SessionLocal
from tests.conftest import authenticated_client


def test_foster_home_crud_and_animal_label_sync() -> None:
    """Creating/editing foster homes keeps linked animals synchronized via FK."""
    client = authenticated_client()

    resp_create = client.post(
        "/lares",
        data={
            "volunteer_name": "Fernanda Costa",
            "contact": "(55) 99800-1122",
            "neighborhood": "Industrial",
            "capacity": "2",
        },
        follow_redirects=False,
    )
    assert resp_create.status_code == 303
    assert "Fernanda Costa" in client.get("/lares").text

    # Rename foster home #1 (Lúcia Schmidt -> Lúcia S. Renomeada) and confirm Thor syncs
    resp_edit = client.post(
        "/lares/1/editar",
        data={
            "volunteer_name": "Lúcia S. Renomeada",
            "contact": "(55) 99611-2233",
            "neighborhood": "Centro",
            "capacity": "3",
        },
        follow_redirects=False,
    )
    assert resp_edit.status_code == 303
    lares_html = client.get("/lares").text
    assert "Lúcia S. Renomeada" in lares_html
    assert "Thor" in lares_html


def test_adoption_prefill_edit_and_delete_restores_animal_status() -> None:
    """Prefill adoption from foster home, edit date/fields, and revert on delete."""
    client = authenticated_client()

    modal_resp = client.get("/modais/nova-adocao?home_id=1&animal_id=4")
    assert modal_resp.status_code == 200
    assert "Lúcia Schmidt" in modal_resp.text
    assert "(55) 99611-2233" in modal_resp.text

    resp_adopt = client.post(
        "/adocoes",
        data={
            "animal_id": "4",
            "adopter_name": "Marcos Pereira",
            "adopter_cpf": "111.222.333-44",
            "adopter_contact": "(55) 99777-8899",
            "adopter_address": "Rua das Flores, 120",
        },
        follow_redirects=False,
    )
    assert resp_adopt.status_code == 303
    assert "Marcos Pereira" in client.get("/lares").text
    assert "Adotado" in client.get("/animais/4").text

    with SessionLocal() as db:
        latest_id = list_adoptions(db)[0].id

    edit_resp = client.post(
        f"/adocoes/{latest_id}/editar",
        data={
            "adopter_name": "Marcos Pereira Junior",
            "adopter_cpf": "111.222.333-44",
            "adopter_contact": "(55) 99777-0000",
            "adopter_address": "Av. Brasil, 500",
            "adoption_date": "24/11/2026",
        },
        follow_redirects=False,
    )
    assert edit_resp.status_code == 303
    lares_html = client.get("/lares").text
    assert "Marcos Pereira Junior" in lares_html
    assert "24/11/2026" in lares_html

    # Deleting the adoption reverts animal #4 from Adotado back to Acolhido
    del_resp = client.post(
        f"/adocoes/{latest_id}/excluir",
        follow_redirects=False,
    )
    assert del_resp.status_code == 303
    with SessionLocal() as db:
        animal = get_animal_by_id(db, 4)
        assert animal is not None
        assert animal.status == "Acolhido"
