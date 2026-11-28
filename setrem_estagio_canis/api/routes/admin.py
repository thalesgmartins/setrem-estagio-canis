"""Personal settings, admin user management, and admin backup routes."""

import logging
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from setrem_estagio_canis.api.auth import require_admin_user, user_has_custom_avatar
from setrem_estagio_canis.api.deps import (
    base_context,
    redirect_with_message,
    require_page_admin,
    require_page_user,
    templates,
)
from setrem_estagio_canis.core.backup import (
    BackupConfig,
    BackupError,
    list_local_backups,
    resolve_local_backup_path,
    run_backup,
    sync_to_rclone,
)
from setrem_estagio_canis.core.config import BACKUP_RCLONE_REMOTE
from setrem_estagio_canis.core.enums import UserRole
from setrem_estagio_canis.database.models import Usuario
from setrem_estagio_canis.database.repository import list_users
from setrem_estagio_canis.database.session import get_db

router = APIRouter(tags=["Administração"])
logger = logging.getLogger(__name__)


@router.get("/configuracoes", response_class=HTMLResponse)
def settings_page(
    request: Request,
    user: Annotated[Usuario, Depends(require_page_user)],
) -> HTMLResponse:
    """Render personal account settings (name, avatar, theme, and admin backups)."""
    is_admin = user.role == UserRole.ADMIN.value
    return templates.TemplateResponse(
        request=request,
        name="configuracoes.html",
        context={
            **base_context(user, "configuracoes", "Configurações"),
            "msg_ok": request.query_params.get("ok"),
            "msg_erro": request.query_params.get("erro"),
            "backups": list_local_backups()[:10] if is_admin else [],
            "rclone_remote": BACKUP_RCLONE_REMOTE if is_admin else "",
        },
    )


@router.post("/admin/backups/executar")
def admin_trigger_backup(
    admin: Annotated[Usuario, Depends(require_admin_user)],
    background_tasks: BackgroundTasks,
) -> RedirectResponse:
    """Trigger an immediate local backup and schedule cloud rclone sync async."""
    _ = admin
    cfg = BackupConfig.from_env()
    try:
        res = run_backup(cfg, sync_remote=False)
    except BackupError as exc:
        logger.error("Erro ao gerar backup manual: %s", exc)
        return redirect_with_message("/configuracoes", "erro", str(exc))

    if cfg.rclone_remote:
        background_tasks.add_task(
            sync_to_rclone,
            res.archive_path,
            cfg.rclone_remote,
            cfg.retention_days,
            cfg.rclone_config,
            cfg.subprocess_timeout,
        )
        msg = (
            f"Backup gerado ({res.archive_path.name}). "
            "Envio para a nuvem iniciado em segundo plano."
        )
    else:
        msg = f"Backup gerado ({res.archive_path.name})."
    return redirect_with_message("/configuracoes", "ok", msg)


@router.get("/admin/backups/{filename}")
def admin_download_backup(
    filename: str,
    admin: Annotated[Usuario, Depends(require_admin_user)],
) -> FileResponse:
    """Download an existing local backup archive (admin only)."""
    _ = admin
    path = resolve_local_backup_path(filename)
    if path is None:
        raise HTTPException(status_code=404, detail="Arquivo de backup não encontrado.")
    return FileResponse(
        path=path,
        media_type="application/gzip",
        filename=path.name,
    )


@router.get("/admin/usuarios", response_class=HTMLResponse)
def admin_users_page(
    request: Request,
    admin: Annotated[Usuario, Depends(require_page_admin)],
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse:
    """Render user approval and permission management page (admins only)."""
    users = list_users(db)
    custom_avatars = {u.id: user_has_custom_avatar(u.id) for u in users}
    return templates.TemplateResponse(
        request=request,
        name="admin_usuarios.html",
        context={
            **base_context(admin, "usuarios", "Usuários e Permissões"),
            "users": users,
            "custom_avatars": custom_avatars,
            "msg_ok": request.query_params.get("ok"),
            "msg_erro": request.query_params.get("erro"),
        },
    )
