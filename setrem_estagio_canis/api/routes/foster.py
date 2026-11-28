"""Temporary foster homes and completed adoption routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from setrem_estagio_canis.api.auth import require_active_user
from setrem_estagio_canis.api.deps import (
    base_context,
    redirect_with_message,
    require_page_user,
    templates,
)
from setrem_estagio_canis.api.schemas import (
    AdoptionForm,
    AdoptionUpdateForm,
    FosterHomeForm,
)
from setrem_estagio_canis.core.enums import AnimalStatus
from setrem_estagio_canis.database.models import Animal, Usuario
from setrem_estagio_canis.database.repository import (
    create_adoption_record,
    create_temporary_home,
    delete_adoption_record,
    delete_temporary_home,
    get_adoption_by_id,
    get_temporary_home_by_id,
    list_adoptions,
    list_animals,
    list_temporary_homes,
    update_adoption_record,
    update_temporary_home,
)
from setrem_estagio_canis.database.session import get_db

router = APIRouter(tags=["Lares e Adoções"])


@router.get("/lares", response_class=HTMLResponse)
def foster_and_adoptions_page(
    request: Request,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse:
    """Render temporary foster homes and adoptions screen via FK relations."""
    homes = list_temporary_homes(db)
    home_animals_map: dict[int, list[Animal]] = {
        home.id: [
            animal
            for animal in home.animals
            if animal.status != AnimalStatus.ADOTADO.value
        ]
        for home in homes
    }

    return templates.TemplateResponse(
        request=request,
        name="lares.html",
        context={
            **base_context(user, "lares", "Lares e Adoções"),
            "foster_homes": homes,
            "home_animals_map": home_animals_map,
            "adoptions": list_adoptions(db),
            "msg_ok": request.query_params.get("ok"),
            "msg_erro": request.query_params.get("erro"),
        },
    )


@router.post("/lares")
def create_foster_home_route(
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
    form: Annotated[FosterHomeForm, Form()],
) -> RedirectResponse:
    """Register a new volunteer temporary home."""
    _ = user
    create_temporary_home(db, form)
    return redirect_with_message("/lares", "ok", "Lar temporário cadastrado")


@router.post("/lares/{home_id}/editar")
def update_foster_home_route(
    home_id: int,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
    form: Annotated[FosterHomeForm, Form()],
) -> RedirectResponse:
    """Update an existing volunteer temporary home."""
    _ = user
    if update_temporary_home(db, home_id, form) is None:
        raise HTTPException(status_code=404, detail="Lar temporário não encontrado.")
    return redirect_with_message("/lares", "ok", "Lar atualizado")


@router.post("/lares/{home_id}/excluir")
def delete_foster_home_route(
    home_id: int,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
) -> RedirectResponse:
    """Remove a volunteer temporary home."""
    _ = user
    if not delete_temporary_home(db, home_id):
        raise HTTPException(status_code=404, detail="Lar temporário não encontrado.")
    return redirect_with_message("/lares", "ok", "Lar removido")


@router.post("/adocoes")
def create_adoption_route(
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
    form: Annotated[AdoptionForm, Form()],
) -> RedirectResponse:
    """Register an adoption and mark the linked animal as Adopted."""
    _ = user
    if create_adoption_record(db, form) is None:
        raise HTTPException(status_code=404, detail="Animal não encontrado.")
    return redirect_with_message("/lares", "ok", "Adoção registrada")


@router.post("/adocoes/{adoption_id}/editar")
def edit_adoption_route(
    adoption_id: int,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
    form: Annotated[AdoptionUpdateForm, Form()],
) -> RedirectResponse:
    """Update an existing adoption record."""
    _ = user
    if update_adoption_record(db, adoption_id, form) is None:
        raise HTTPException(status_code=404, detail="Adoção não encontrada.")
    return redirect_with_message("/lares", "ok", "Adoção atualizada")


@router.post("/adocoes/{adoption_id}/excluir")
def delete_adoption_route(
    adoption_id: int,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
) -> RedirectResponse:
    """Delete an adoption record and restore linked animal status when applicable."""
    _ = user
    if not delete_adoption_record(db, adoption_id):
        raise HTTPException(status_code=404, detail="Adoção não encontrada.")
    return redirect_with_message("/lares", "ok", "Adoção removida")


@router.get("/modais/novo-lar", response_class=HTMLResponse)
def modal_new_foster_home(
    request: Request,
    user: Annotated[Usuario, Depends(require_active_user)],
) -> HTMLResponse:
    """Render modal form for registering a new foster home."""
    _ = user
    return templates.TemplateResponse(
        request=request,
        name="fragments/modal_foster_home.html",
        context={"home": None},
    )


@router.get("/modais/editar-lar/{home_id}", response_class=HTMLResponse)
def modal_edit_foster_home(
    home_id: int,
    request: Request,
    user: Annotated[Usuario, Depends(require_active_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse:
    """Render modal form for editing an existing foster home."""
    _ = user
    home = get_temporary_home_by_id(db, home_id)
    if home is None:
        raise HTTPException(status_code=404, detail="Lar temporário não encontrado.")
    return templates.TemplateResponse(
        request=request,
        name="fragments/modal_foster_home.html",
        context={"home": home},
    )


@router.get("/modais/nova-adocao", response_class=HTMLResponse)
def modal_new_adoption(
    request: Request,
    user: Annotated[Usuario, Depends(require_active_user)],
    db: Annotated[Session, Depends(get_db)],
    home_id: int | None = None,
    animal_id: int | None = None,
) -> HTMLResponse:
    """Render modal form for registering a completed adoption (with foster prefill)."""
    _ = user
    animals = [a for a in list_animals(db) if a.status != AnimalStatus.ADOTADO.value]
    homes = list_temporary_homes(db)
    prefill_home = get_temporary_home_by_id(db, home_id) if home_id else None

    return templates.TemplateResponse(
        request=request,
        name="fragments/modal_new_adoption.html",
        context={
            "animals": animals,
            "foster_homes": homes,
            "prefill_home": prefill_home,
            "selected_animal_id": animal_id,
        },
    )


@router.get("/modais/editar-adocao/{adoption_id}", response_class=HTMLResponse)
def modal_edit_adoption(
    adoption_id: int,
    request: Request,
    user: Annotated[Usuario, Depends(require_active_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse:
    """Render modal form for editing an existing adoption record."""
    _ = user
    adoption = get_adoption_by_id(db, adoption_id)
    if adoption is None:
        raise HTTPException(status_code=404, detail="Adoção não encontrada.")
    return templates.TemplateResponse(
        request=request,
        name="fragments/modal_edit_adoption.html",
        context={"adoption": adoption},
    )
