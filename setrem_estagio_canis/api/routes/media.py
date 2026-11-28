"""Media serving routes for animal photos and stock thumbnails."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from setrem_estagio_canis.api.auth import require_active_user
from setrem_estagio_canis.core.config import UPLOAD_DIR
from setrem_estagio_canis.database.models import Usuario
from setrem_estagio_canis.database.repository import (
    get_animal_photo_by_id,
    get_stock_item_by_id,
)
from setrem_estagio_canis.database.session import get_db

router = APIRouter(tags=["Mídia"])


@router.get("/media/animais/{photo_id}")
def serve_animal_photo(
    photo_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Serve a downscaled WebP photo of an animal (public for adoption catalog)."""
    photo = get_animal_photo_by_id(db, photo_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="Foto não encontrada.")
    path = UPLOAD_DIR / "animals" / photo.filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Arquivo de foto não encontrado.")
    return Response(
        content=path.read_bytes(),
        media_type="image/webp",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/media/estoque/{item_id}")
def serve_stock_photo(
    item_id: int,
    user: Annotated[Usuario, Depends(require_active_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Serve a downscaled WebP thumbnail for a stock item."""
    _ = user
    item = get_stock_item_by_id(db, item_id)
    if item is None or not item.image_filename:
        raise HTTPException(status_code=404, detail="Imagem não encontrada.")
    path = UPLOAD_DIR / "stock" / item.image_filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="Arquivo de imagem não encontrado.")
    return Response(
        content=path.read_bytes(),
        media_type="image/webp",
        headers={"Cache-Control": "public, max-age=86400"},
    )
