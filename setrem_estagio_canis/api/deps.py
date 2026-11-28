"""Shared FastAPI dependencies, Jinja2 templates, and media helpers."""

import logging
import urllib.parse
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile as StarletteUploadFile

from setrem_estagio_canis.api.auth import (
    get_current_user_optional,
    user_has_custom_avatar,
)
from setrem_estagio_canis.api.schemas import AnimalForm, StockItemForm
from setrem_estagio_canis.core.config import UPLOAD_DIR
from setrem_estagio_canis.core.enums import UserRole
from setrem_estagio_canis.core.images import MAX_IMAGE_UPLOAD_BYTES, save_resized_webp
from setrem_estagio_canis.database.models import Usuario
from setrem_estagio_canis.database.repository import add_animal_photo
from setrem_estagio_canis.database.session import get_db

logger = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class PageAuthRedirect(Exception):
    """Raised by HTML page dependencies when the user must be redirected."""

    def __init__(self, url: str, clear_cookie: bool = False) -> None:
        super().__init__(url)
        self.url = url
        self.clear_cookie = clear_cookie


def require_page_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> Usuario:
    """Require an active volunteer/admin for full-page HTML routes."""
    user = get_current_user_optional(request, db)
    if user is None:
        raise PageAuthRedirect(url="/login")
    if not user.ativo:
        msg = urllib.parse.quote_plus("Conta desativada pela coordenação.")
        raise PageAuthRedirect(url=f"/login?erro={msg}", clear_cookie=True)
    if user.role == UserRole.PENDENTE.value:
        raise PageAuthRedirect(url="/aguardando-aprovacao")
    return user


def require_page_admin(
    user: Annotated[Usuario, Depends(require_page_user)],
) -> Usuario:
    """Require an active administrator for full-page admin HTML routes."""
    if user.role != UserRole.ADMIN.value:
        raise PageAuthRedirect(url="/")
    return user


def base_context(user: Usuario, active_page: str, page_title: str) -> dict[str, object]:
    """Build shared Jinja2 template context for authenticated pages."""
    return {
        "current_user": user,
        "tem_avatar": user_has_custom_avatar(user.id),
        "active_page": active_page,
        "page_title": page_title,
    }


def redirect_with_message(path: str, param: str, message: str) -> RedirectResponse:
    """Build a 303 RedirectResponse with an URL-encoded flash query parameter."""
    encoded = urllib.parse.quote_plus(message)
    return RedirectResponse(url=f"{path}?{param}={encoded}", status_code=303)


def parse_amount_to_cents(raw_value: str) -> int:
    """Parse Brazilian or decimal currency input into non-negative integer cents."""
    cleaned = raw_value.strip().replace("R$", "").replace(" ", "")
    if "," in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="Valor financeiro inválido."
        ) from exc
    return max(0, round(value * 100))


def sanitize_csv_cell(value: str) -> str:
    """Neutralize spreadsheet formula injection prefixes in exported CSV cells."""
    if value and value.startswith(_CSV_FORMULA_PREFIXES):
        return f"'{value}"
    return value


def remove_uploaded_file(subdir: str, filename: str | None) -> None:
    """Safely remove an uploaded media file from disk if it exists."""
    if not filename:
        return
    base = (UPLOAD_DIR / subdir).resolve()
    target = (base / filename).resolve()
    if target.parent != base:
        return
    try:
        target.unlink(missing_ok=True)
    except OSError as exc:
        logger.error("Falha ao remover arquivo de mídia %s: %s", target.name, exc)


async def parse_animal_upload_form(
    request: Request,
) -> tuple[AnimalForm, list[StarletteUploadFile]]:
    """Parse multipart or urlencoded animal form alongside optional photo files."""
    raw = await request.form()
    fields = {k: v for k, v in raw.items() if isinstance(v, str)}
    fotos = [
        item for item in raw.getlist("fotos") if isinstance(item, StarletteUploadFile)
    ]
    try:
        return AnimalForm.model_validate(fields), fotos
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc


async def parse_stock_upload_form(
    request: Request,
) -> tuple[StockItemForm, StarletteUploadFile | None]:
    """Parse multipart or urlencoded stock item form alongside optional image."""
    raw = await request.form()
    fields = {k: v for k, v in raw.items() if isinstance(v, str)}
    img_raw = raw.get("imagem")
    imagem = img_raw if isinstance(img_raw, StarletteUploadFile) else None
    try:
        return StockItemForm.model_validate(fields), imagem
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc


async def store_animal_uploads(
    db: Session, animal_id: int, fotos: Sequence[StarletteUploadFile]
) -> int:
    """Downscale and persist uploaded square WebP photos for an animal."""
    animals_dir = UPLOAD_DIR / "animals"
    saved = 0
    for upload in fotos:
        if not upload or not upload.filename:
            continue
        raw = await upload.read(MAX_IMAGE_UPLOAD_BYTES + 1)
        if not raw or len(raw) > MAX_IMAGE_UPLOAD_BYTES:
            continue
        filename = f"animal_{animal_id}_{uuid.uuid4().hex[:10]}.webp"
        dest = animals_dir / filename
        if save_resized_webp(raw, dest, max_dimension=1080, quality=82, square=True):
            add_animal_photo(db, animal_id=animal_id, filename=filename)
            saved += 1
    return saved
