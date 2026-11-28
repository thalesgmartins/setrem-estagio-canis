"""Main FastAPI entrypoint for the Laika operational management system."""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from alembic import command
from alembic.config import Config
from alembic.util.exc import CommandError
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from setrem_estagio_canis.api import auth
from setrem_estagio_canis.api.deps import PageAuthRedirect
from setrem_estagio_canis.api.routes import web_router
from setrem_estagio_canis.core.config import (
    APP_VERSION,
    DEFAULT_SECRET_KEY,
    SECRET_KEY,
    SEED_DEMO_DATA,
)
from setrem_estagio_canis.core.dashboard import calculate_metrics
from setrem_estagio_canis.database.models import Base
from setrem_estagio_canis.database.seed import seed_initial_data
from setrem_estagio_canis.database.session import SessionLocal, engine, get_db

if not logging.getLogger().handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

_LOGGER = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
STATIC_DIR = BASE_DIR / "static"


def init_database() -> None:
    """Apply Alembic migrations (or create_all in tests) and seed if enabled."""
    is_testing = bool(os.getenv("TESTING"))
    if not is_testing and SECRET_KEY == DEFAULT_SECRET_KEY:
        _LOGGER.error(
            "ALERTA DE SEGURANÇA: SECRET_KEY está com o valor padrão de "
            "desenvolvimento. Defina uma chave forte no .env."
        )

    ini_path = PROJECT_ROOT / "alembic.ini"
    if not is_testing and ini_path.exists():
        try:
            alembic_cfg = Config(str(ini_path))
            alembic_cfg.set_main_option(
                "script_location", str(PROJECT_ROOT / "alembic")
            )
            command.upgrade(alembic_cfg, "head")
        except (SQLAlchemyError, CommandError, OSError) as exc:
            _LOGGER.exception("Falha crítica ao executar migrações Alembic: %s", exc)
            raise
    else:
        Base.metadata.create_all(bind=engine)

    if SEED_DEMO_DATA:
        with SessionLocal() as db:
            seed_initial_data(db)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Ensure database schema and seed data exist on startup."""
    init_database()
    yield


app = FastAPI(
    title="Laika — Gestão Operacional",
    description=(
        "Sistema de gestão de animais acolhidos, lares temporários, adoções, "
        "suprimentos e financeiro da ONG Patas e Pelos"
    ),
    version=APP_VERSION,
    lifespan=lifespan,
)


@app.exception_handler(PageAuthRedirect)
async def _handle_page_auth_redirect(
    _request: Request, exc: PageAuthRedirect
) -> RedirectResponse:
    """Translate HTML page auth failures into clean HTTP 303 redirects."""
    response = RedirectResponse(url=exc.url, status_code=303)
    if exc.clear_cookie:
        response.delete_cookie("access_token")
    return response


@app.get("/health", tags=["Sistema"])
def healthcheck(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    """Verify database connectivity for Docker Swarm and Traefik healthchecks."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        _LOGGER.error("Healthcheck falhou ao consultar o banco: %s", exc)
        raise HTTPException(status_code=503, detail="Banco indisponível.") from exc
    return {"status": "ok", "version": APP_VERSION}


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

app.include_router(auth.router)
app.include_router(web_router)

__all__ = ["app", "calculate_metrics", "init_database"]


if __name__ == "__main__":
    import uvicorn

    _LOGGER.info("Iniciando Laika v%s na porta 8000...", APP_VERSION)
    uvicorn.run(
        "setrem_estagio_canis.main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
    )
