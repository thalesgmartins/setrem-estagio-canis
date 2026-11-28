"""Animal management, photo gallery, clinic visits, and adoption term routes."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile as StarletteUploadFile

from setrem_estagio_canis.api.auth import require_active_user
from setrem_estagio_canis.api.deps import (
    base_context,
    parse_animal_upload_form,
    redirect_with_message,
    remove_uploaded_file,
    require_page_user,
    store_animal_uploads,
    templates,
)
from setrem_estagio_canis.api.schemas import AnimalForm, ClinicalEventForm
from setrem_estagio_canis.database.models import Usuario
from setrem_estagio_canis.database.repository import (
    add_clinical_event,
    create_animal,
    delete_animal,
    delete_animal_photo,
    get_animal_by_id,
    list_animals,
    list_temporary_homes,
    set_primary_animal_photo,
    update_animal,
)
from setrem_estagio_canis.database.session import get_db

router = APIRouter(tags=["Animais"])


@router.get("/animais", response_class=HTMLResponse)
def animals_page(
    request: Request,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse:
    """Render the dedicated animal management directory."""
    return templates.TemplateResponse(
        request=request,
        name="animais.html",
        context={
            **base_context(user, "animais", "Animais"),
            "animals": list_animals(db),
            "msg_ok": request.query_params.get("ok"),
            "msg_erro": request.query_params.get("erro"),
        },
    )


@router.post("/animais")
async def create_animal_route(
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
    payload: Annotated[
        tuple[AnimalForm, list[StarletteUploadFile]],
        Depends(parse_animal_upload_form),
    ],
) -> RedirectResponse:
    """Persist a new rescued animal along with optional downscaled WebP photos."""
    _ = user
    form, fotos = payload
    animal = create_animal(db, form)
    if fotos:
        await store_animal_uploads(db, animal.id, fotos)
    return redirect_with_message("/animais", "ok", "Animal cadastrado")


@router.get("/animais/busca", response_class=HTMLResponse)
def search_animals(
    request: Request,
    user: Annotated[Usuario, Depends(require_active_user)],
    db: Annotated[Session, Depends(get_db)],
    termo: str = "",
    status_filtro: str = "",
) -> HTMLResponse:
    """Filter animals dynamically using HTMX partial requests."""
    _ = user
    filtered = list_animals(db, query=termo, status_filter=status_filtro)
    return templates.TemplateResponse(
        request=request,
        name="fragments/animal_table.html",
        context={"animals": filtered},
    )


@router.get("/animais/{animal_id}", response_class=HTMLResponse)
def animal_detail_page(
    animal_id: int,
    request: Request,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse:
    """Render full editable management page for a single animal."""
    animal = get_animal_by_id(db, animal_id)
    if animal is None:
        raise HTTPException(status_code=404, detail="Animal não encontrado.")

    homes = list_temporary_homes(db)
    return templates.TemplateResponse(
        request=request,
        name="animal_editar.html",
        context={
            **base_context(user, "animais", f"Animal · {animal.name}"),
            "animal": animal,
            "foster_homes": homes,
            "location_options": [h.display_label for h in homes],
            "msg_ok": request.query_params.get("ok"),
            "msg_erro": request.query_params.get("erro"),
        },
    )


@router.post("/animais/{animal_id}/editar")
def edit_animal_route(
    animal_id: int,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
    form: Annotated[AnimalForm, Form()],
) -> RedirectResponse:
    """Save edits to an animal (including foster home or status transfer)."""
    _ = user
    if update_animal(db, animal_id, form) is None:
        raise HTTPException(status_code=404, detail="Animal não encontrado.")
    return redirect_with_message(f"/animais/{animal_id}", "ok", "Alterações salvas")


@router.post("/animais/{animal_id}/fotos")
async def upload_animal_photos_route(
    animal_id: int,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
    fotos: Annotated[list[UploadFile], File()],
) -> RedirectResponse:
    """Upload one or more downscaled square photos for an existing animal."""
    _ = user
    if get_animal_by_id(db, animal_id) is None:
        raise HTTPException(status_code=404, detail="Animal não encontrado.")

    saved = await store_animal_uploads(db, animal_id, fotos)
    if saved == 0:
        return redirect_with_message(
            f"/animais/{animal_id}",
            "erro",
            "Nenhuma imagem válida enviada.",
        )
    return redirect_with_message(f"/animais/{animal_id}", "ok", "Fotos adicionadas")


@router.post("/animais/{animal_id}/fotos/{photo_id}/principal")
def set_primary_photo_route(
    animal_id: int,
    photo_id: int,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
) -> RedirectResponse:
    """Mark a photo as the primary cover photo for an animal."""
    _ = user
    if not set_primary_animal_photo(db, animal_id=animal_id, photo_id=photo_id):
        raise HTTPException(status_code=404, detail="Foto não encontrada.")
    return redirect_with_message(
        f"/animais/{animal_id}", "ok", "Foto principal atualizada"
    )


@router.post("/animais/{animal_id}/fotos/{photo_id}/excluir")
def delete_animal_photo_route(
    animal_id: int,
    photo_id: int,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
) -> RedirectResponse:
    """Delete a photo from an animal and remove its file from disk."""
    _ = user
    filename = delete_animal_photo(db, animal_id=animal_id, photo_id=photo_id)
    if filename is None:
        raise HTTPException(status_code=404, detail="Foto não encontrada.")
    remove_uploaded_file("animals", filename)
    return redirect_with_message(f"/animais/{animal_id}", "ok", "Foto removida")


@router.post("/animais/{animal_id}/excluir")
def delete_animal_route(
    animal_id: int,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
) -> RedirectResponse:
    """Remove an animal record and clean up all associated photo files on disk."""
    _ = user
    deleted_photos = delete_animal(db, animal_id)
    if deleted_photos is None:
        raise HTTPException(status_code=404, detail="Animal não encontrado.")
    for filename in deleted_photos:
        remove_uploaded_file("animals", filename)
    return redirect_with_message("/animais", "ok", "Registro removido")


@router.post("/animais/{animal_id}/atendimentos")
def add_clinical_event_route(
    animal_id: int,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
    form: Annotated[ClinicalEventForm, Form()],
) -> RedirectResponse:
    """Persist a partner veterinary visit note and reload the animal page."""
    _ = user
    if add_clinical_event(db, animal_id, form) is None:
        raise HTTPException(status_code=404, detail="Animal não encontrado.")
    return redirect_with_message(
        f"/animais/{animal_id}", "ok", "Registro de consulta salvo"
    )


@router.get("/modais/novo-resgate", response_class=HTMLResponse)
def modal_new_rescue(
    request: Request,
    user: Annotated[Usuario, Depends(require_active_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse:
    """Render modal form for registering a new animal."""
    _ = user
    homes = list_temporary_homes(db)
    return templates.TemplateResponse(
        request=request,
        name="fragments/modal_new_rescue.html",
        context={
            "foster_homes": homes,
            "location_options": [h.display_label for h in homes],
        },
    )


@router.get("/termo-adocao/{animal_id}", response_class=HTMLResponse)
def generate_adoption_term(
    animal_id: int,
    request: Request,
    user: Annotated[Usuario, Depends(require_active_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse:
    """Render a printable adoption agreement term for a specific animal."""
    _ = user
    animal = get_animal_by_id(db, animal_id)
    if animal is None:
        raise HTTPException(
            status_code=404,
            detail=f"Animal com identificador {animal_id} não encontrado.",
        )

    return templates.TemplateResponse(
        request=request,
        name="termo_adocao.html",
        context={"animal": animal, "current_year": date.today().year},
    )
