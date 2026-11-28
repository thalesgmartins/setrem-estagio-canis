"""Public routes (login, pending approval room, and public adoption catalog)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from setrem_estagio_canis.api.auth import get_current_user_optional
from setrem_estagio_canis.api.deps import templates
from setrem_estagio_canis.core.config import (
    ONG_CITY,
    ONG_WHATSAPP,
    google_oauth_configured,
)
from setrem_estagio_canis.core.enums import AnimalStatus, UserRole
from setrem_estagio_canis.database.repository import (
    get_animal_by_id,
    list_adoptable_animals,
)
from setrem_estagio_canis.database.session import get_db

router = APIRouter(tags=["Público"])
_ADOPTABLE_STATUSES = {AnimalStatus.DISPONIVEL.value, "Disponivel para Adocao"}


@router.get("/login", response_model=None)
def login_page(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    erro: str | None = None,
) -> HTMLResponse | RedirectResponse:
    """Render login page or redirect to dashboard when already authenticated."""
    user = get_current_user_optional(request, db)
    if user is not None and user.ativo:
        if user.role == UserRole.PENDENTE.value:
            return RedirectResponse(url="/aguardando-aprovacao", status_code=303)
        return RedirectResponse(url="/", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "erro": erro or request.query_params.get("erro"),
            "google_oauth_ativo": google_oauth_configured(),
        },
    )


@router.get("/aguardando-aprovacao", response_model=None)
def pending_approval_page(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse | RedirectResponse:
    """Display waiting room screen for first-time Google users pending approval."""
    user = get_current_user_optional(request, db)
    if user is None:
        return RedirectResponse(url="/login", status_code=303)
    if user.ativo and user.role in {UserRole.ADMIN.value, UserRole.VOLUNTARIO.value}:
        return RedirectResponse(url="/", status_code=303)
    return templates.TemplateResponse(
        request=request,
        name="aguardando_aprovacao.html",
        context={"current_user": user},
    )


@router.get("/adocao", response_class=HTMLResponse)
def public_adoption_catalog(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse:
    """Render the public adoption catalog (no login required)."""
    animals = list_adoptable_animals(db)
    return templates.TemplateResponse(
        request=request,
        name="catalogo_adocao.html",
        context={
            "animals": animals,
            "ong_whatsapp": ONG_WHATSAPP,
            "ong_city": ONG_CITY,
        },
    )


@router.get("/adocao/busca", response_class=HTMLResponse)
def public_adoption_search(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    especie: str = "",
    porte: str = "",
) -> HTMLResponse:
    """Filter public adoption catalog cards via HTMX."""
    animals = list_adoptable_animals(db, species=especie, size=porte)
    return templates.TemplateResponse(
        request=request,
        name="fragments/catalogo_cards.html",
        context={"animals": animals, "ong_whatsapp": ONG_WHATSAPP},
    )


@router.get("/adocao/{animal_id}", response_class=HTMLResponse)
def public_adoption_detail(
    animal_id: int,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse:
    """Render public detail modal with photo gallery for an adoptable animal."""
    animal = get_animal_by_id(db, animal_id)
    if animal is None or animal.status not in _ADOPTABLE_STATUSES:
        raise HTTPException(
            status_code=404, detail="Animal não disponível para adoção."
        )
    return templates.TemplateResponse(
        request=request,
        name="fragments/catalogo_detail.html",
        context={"animal": animal, "ong_whatsapp": ONG_WHATSAPP},
    )
