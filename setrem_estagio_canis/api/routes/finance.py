"""NGO financial control, accountability ledger, and sanitized CSV export routes."""

import csv
import io
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from setrem_estagio_canis.api.auth import require_active_user
from setrem_estagio_canis.api.deps import (
    base_context,
    parse_amount_to_cents,
    require_page_user,
    sanitize_csv_cell,
    templates,
)
from setrem_estagio_canis.api.schemas import FinancialEntryForm
from setrem_estagio_canis.core.enums import TransactionStatus, TransactionType
from setrem_estagio_canis.database.models import FinancialTransaction, Usuario
from setrem_estagio_canis.database.repository import (
    calculate_financial_summary,
    create_financial_transaction,
    get_animal_by_id,
    list_animals,
    list_financial_transactions,
    mark_transaction_paid,
)
from setrem_estagio_canis.database.session import get_db

router = APIRouter(tags=["Financeiro"])


@router.get("/financeiro", response_class=HTMLResponse)
def financial_page(
    request: Request,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse:
    """Render the NGO financial control and accountability dashboard."""
    transactions = list_financial_transactions(db)
    summary = calculate_financial_summary(transactions)
    return templates.TemplateResponse(
        request=request,
        name="financeiro.html",
        context={
            **base_context(user, "financeiro", "Financeiro"),
            "transactions": transactions,
            "summary": summary,
        },
    )


@router.get("/financeiro/busca", response_class=HTMLResponse)
def search_financial(
    request: Request,
    user: Annotated[Usuario, Depends(require_active_user)],
    db: Annotated[Session, Depends(get_db)],
    tipo: str = "",
    categoria: str = "",
) -> HTMLResponse:
    """Filter financial transactions via HTMX."""
    _ = user
    transactions = list_financial_transactions(db, tx_type=tipo, category=categoria)
    return templates.TemplateResponse(
        request=request,
        name="fragments/financial_table.html",
        context={"transactions": transactions},
    )


@router.post("/financeiro/lancamentos")
def create_financial_route(
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
    form: Annotated[FinancialEntryForm, Form()],
) -> RedirectResponse:
    """Create a new income or expense record for the NGO."""
    normalized_type = (
        TransactionType.ENTRADA.value
        if form.tx_type.strip().lower() == "entrada"
        else TransactionType.SAIDA.value
    )
    normalized_status = (
        TransactionStatus.PENDENTE.value
        if form.status.strip().lower() == "pendente"
        else TransactionStatus.PAGO.value
    )
    related_name = form.related_animal.strip() or None
    animal_id = form.animal_id
    if animal_id is not None:
        linked = get_animal_by_id(db, animal_id)
        if linked is not None:
            related_name = linked.name
        else:
            animal_id = None

    tx = FinancialTransaction(
        tx_date=date.today(),
        tx_type=normalized_type,
        category=form.category.strip(),
        description=form.description.strip(),
        amount_cents=parse_amount_to_cents(form.amount),
        payment_method=form.payment_method.strip() or "PIX",
        status=normalized_status,
        animal_id=animal_id,
        related_animal=related_name,
        created_by=user.email,
    )
    create_financial_transaction(db, tx)
    return RedirectResponse(url="/financeiro", status_code=303)


@router.post("/financeiro/lancamentos/{tx_id}/pagar")
def mark_financial_paid_route(
    tx_id: int,
    user: Annotated[Usuario, Depends(require_page_user)],
    db: Annotated[Session, Depends(get_db)],
) -> RedirectResponse:
    """Mark a pending expense as paid."""
    _ = user
    if mark_transaction_paid(db, tx_id) is None:
        raise HTTPException(status_code=404, detail="Lançamento não encontrado.")
    return RedirectResponse(url="/financeiro", status_code=303)


@router.get("/financeiro/exportar-csv")
def export_financial_csv(
    user: Annotated[Usuario, Depends(require_active_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Export NGO financial transactions as a formula-safe UTF-8 CSV."""
    _ = user
    transactions = list_financial_transactions(db)
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(
        [
            "Data",
            "Tipo",
            "Categoria",
            "Descrição",
            "Animal",
            "Forma de Pagamento",
            "Status",
            "Valor",
        ]
    )
    for tx in transactions:
        writer.writerow(
            [
                tx.tx_date_br,
                sanitize_csv_cell(tx.tx_type),
                sanitize_csv_cell(tx.category),
                sanitize_csv_cell(tx.description),
                sanitize_csv_cell(tx.related_animal or ""),
                sanitize_csv_cell(tx.payment_method),
                sanitize_csv_cell(tx.status),
                tx.amount_brl,
            ]
        )

    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="prestacao-contas-laika.csv"'
        },
    )


@router.get("/modais/novo-lancamento", response_class=HTMLResponse)
def modal_new_financial(
    request: Request,
    user: Annotated[Usuario, Depends(require_active_user)],
    db: Annotated[Session, Depends(get_db)],
) -> HTMLResponse:
    """Render modal form for registering a financial income or expense."""
    _ = user
    return templates.TemplateResponse(
        request=request,
        name="fragments/modal_new_financial.html",
        context={"animals": list_animals(db)},
    )
