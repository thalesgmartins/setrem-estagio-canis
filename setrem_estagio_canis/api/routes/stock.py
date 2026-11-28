"""Supplies and food stock management routes."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile as StarletteUploadFile

from setrem_estagio_canis.api.auth import require_active_user
from setrem_estagio_canis.api.deps import (
    base_context,
    parse_stock_upload_form,
    redirect_with_message,
    remove_uploaded_file,
    require_page_user,
    templates,
)
from setrem_estagio_canis.api.schemas import StockItemForm, StockMovementForm
from setrem_estagio_canis.core.config import UPLOAD_DIR
from setrem_estagio_canis.core.images import MAX_IMAGE_UPLOAD_BYTES, save_resized_webp
from setrem_estagio_canis.database.models import Usuario
from setrem_estagio_canis.database.repository import (
    create_stock_item,
    delete_stock_item,
    get_stock_item_by_id,
    list_stock,
    register_stock_movement,
    update_stock_item,
)
from setrem_estagio_canis.database.session import get_db

router = APIRouter(tags=["Estoque"])


async def _store_stock_image(imagem: StarletteUploadFile | None) -> str | None:
    """Downscale and store an optional 512x512 square WebP stock item image."""
    if not imagem or not imagem.filename:
        return None
    raw = await imagem.read(MAX_IMAGE_UPLOAD_BYTES + 1)
    if not raw or len(raw) > MAX_IMAGE_UPLOAD_BYTES:
        return None
    candidate = f"stock_{uuid.uuid4().hex[:10]}.webp"
    dest = UPLOAD_DIR / "stock" / candidate
    if save_resized_webp(raw, dest, max_dimension=512, quality=82, square=True):
        return candidate
    return None


@router.get("/estoque", response_class=HTMLResponse)
def stock_page(
    request: Request,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse:
    """Render the NGO supplies and food inventory screen."""
    return templates.TemplateResponse(
        request=request,
        name="estoque.html",
        context={
            **base_context(user, "estoque", "Estoque"),
            "stock_items": list_stock(db),
            "msg_ok": request.query_params.get("ok"),
            "msg_erro": request.query_params.get("erro"),
        },
    )


@router.get("/estoque/busca", response_class=HTMLResponse)
def search_stock(
    request: Request,
    user: Annotated[Usuario, Depends(require_active_user)],
    db: Annotated[Session, Depends(get_db)],
    categoria: str = "",
    termo: str = "",
) -> HTMLResponse:
    """Filter inventory items by category and search query."""
    _ = user
    filtered = list_stock(db, category=categoria, query=termo)
    return templates.TemplateResponse(
        request=request,
        name="fragments/stock_table.html",
        context={"stock_items": filtered},
    )


@router.post("/estoque/itens")
async def create_stock_item_route(
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
    payload: Annotated[
        tuple[StockItemForm, StarletteUploadFile | None],
        Depends(parse_stock_upload_form),
    ],
) -> RedirectResponse:
    """Register a new item in NGO supplies stock with optional square thumbnail."""
    _ = user
    form, imagem = payload
    image_filename = await _store_stock_image(imagem)
    create_stock_item(db, form, image_filename=image_filename)
    return redirect_with_message("/estoque", "ok", "Item cadastrado")


@router.post("/estoque/itens/{item_id}/editar")
async def edit_stock_item_route(
    item_id: int,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
    payload: Annotated[
        tuple[StockItemForm, StarletteUploadFile | None],
        Depends(parse_stock_upload_form),
    ],
) -> RedirectResponse:
    """Update an existing stock item and replace its thumbnail when provided."""
    _ = user
    form, imagem = payload
    new_image = await _store_stock_image(imagem)
    updated, replaced = update_stock_item(
        db, item_id, form, new_image_filename=new_image
    )
    if updated is None:
        remove_uploaded_file("stock", new_image)
        raise HTTPException(status_code=404, detail="Item de estoque não encontrado.")
    remove_uploaded_file("stock", replaced)
    return redirect_with_message("/estoque", "ok", "Item atualizado")


@router.post("/estoque/itens/{item_id}/excluir")
def delete_stock_item_route(
    item_id: int,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
) -> RedirectResponse:
    """Remove a stock item and clean up its thumbnail file from disk."""
    _ = user
    deleted, old_image = delete_stock_item(db, item_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Item de estoque não encontrado.")
    remove_uploaded_file("stock", old_image)
    return redirect_with_message("/estoque", "ok", "Item removido")


@router.post("/estoque/movimentacao")
def register_stock_movement_route(
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
    form: Annotated[StockMovementForm, Form()],
) -> RedirectResponse:
    """Apply an inventory entry or exit and redirect back to stock view."""
    _ = user
    updated = register_stock_movement(
        db=db,
        item_id=form.item_id,
        movement_type=form.movement_type,
        quantity=form.quantity,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Item de estoque não encontrado.")
    return redirect_with_message("/estoque", "ok", "Saldo atualizado")


@router.get("/modais/novo-item-estoque", response_class=HTMLResponse)
def modal_new_stock_item(
    request: Request,
    user: Annotated[Usuario, Depends(require_active_user)],
) -> HTMLResponse:
    """Render modal form for creating a new stock item."""
    _ = user
    return templates.TemplateResponse(
        request=request,
        name="fragments/modal_new_stock_item.html",
        context={"item": None},
    )


@router.get("/modais/editar-item-estoque/{item_id}", response_class=HTMLResponse)
def modal_edit_stock_item(
    item_id: int,
    request: Request,
    user: Annotated[Usuario, Depends(require_active_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse:
    """Render modal form for editing or deleting an existing stock item."""
    _ = user
    item = get_stock_item_by_id(db, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item de estoque não encontrado.")
    return templates.TemplateResponse(
        request=request,
        name="fragments/modal_new_stock_item.html",
        context={"item": item},
    )


@router.get("/modais/movimentacao-estoque", response_class=HTMLResponse)
def modal_stock_movement(
    request: Request,
    user: Annotated[Usuario, Depends(require_active_user)],
    db: Annotated[Session, Depends(get_db)],
    item_id: int | None = None,
) -> HTMLResponse:
    """Render modal form for logging a stock entry or exit."""
    _ = user
    return templates.TemplateResponse(
        request=request,
        name="fragments/modal_stock_movement.html",
        context={"stock_items": list_stock(db), "selected_item_id": item_id},
    )
