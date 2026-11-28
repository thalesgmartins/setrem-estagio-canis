"""Dashboard overview and global HTMX search routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from setrem_estagio_canis.api.auth import require_active_user
from setrem_estagio_canis.api.deps import base_context, require_page_user, templates
from setrem_estagio_canis.core.dashboard import get_priority_alerts
from setrem_estagio_canis.database.models import Usuario
from setrem_estagio_canis.database.repository import (
    get_dashboard_metrics_sql,
    get_financial_summary_sql,
    list_animals,
    list_critical_stock,
    list_pending_expenses,
    list_recent_animals,
    list_stock,
)
from setrem_estagio_canis.database.session import get_db

router = APIRouter(tags=["Dashboard"])


@router.get("/", response_class=HTMLResponse)
def index(
    request: Request,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse:
    """Render main operational dashboard using SQL-aggregated KPIs."""
    metrics = get_dashboard_metrics_sql(db)
    fin_summary = get_financial_summary_sql(db)
    alerts = get_priority_alerts(
        list_critical_stock(db),
        list_pending_expenses(db),
    )
    recent_animals = list_recent_animals(db, limit=5)

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            **base_context(user, "dashboard", "Visão Geral"),
            "metrics": metrics,
            "animals": recent_animals,
            "foster_homes_count": metrics["foster_homes_count"],
            "alerts": alerts,
            "fin_summary": fin_summary,
        },
    )


@router.get("/busca-global", response_class=HTMLResponse)
def global_search(
    request: Request,
    user: Annotated[Usuario, Depends(require_active_user)],
    db: Annotated[Session, Depends(get_db)],
    q: str = "",
) -> HTMLResponse:
    """Search across animals and stock items via HTMX."""
    _ = user
    query = q.strip()
    if len(query) < 2:
        return HTMLResponse("")

    return templates.TemplateResponse(
        request=request,
        name="fragments/global_search.html",
        context={
            "query": query,
            "animals": list_animals(db, query=query, limit=4),
            "stock_items": list_stock(db, query=query, limit=4),
        },
    )
