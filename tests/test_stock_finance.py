"""Supplies stock CRUD, financial ledger, CSV sanitization, and dashboard tests."""

import io

from PIL import Image

from setrem_estagio_canis.core.config import UPLOAD_DIR
from setrem_estagio_canis.core.dashboard import calculate_metrics, get_priority_alerts
from setrem_estagio_canis.database.repository import (
    get_dashboard_metrics_sql,
    get_financial_summary_sql,
    list_animals,
    list_financial_transactions,
    list_stock,
)
from setrem_estagio_canis.database.session import SessionLocal
from tests.conftest import authenticated_client, make_test_image


def test_dashboard_sql_metrics_match_in_memory_metrics_and_alerts() -> None:
    """Ensure SQL dashboard metrics agree with in-memory calculations and alerts."""
    with SessionLocal() as db:
        animals = list_animals(db)
        stock = list_stock(db)
        transactions = list_financial_transactions(db)
        sql_metrics = get_dashboard_metrics_sql(db)
        sql_fin = get_financial_summary_sql(db)

    mem_metrics = calculate_metrics(animals, stock)
    alerts = get_priority_alerts(stock, transactions)

    assert sql_metrics["total_animals"] == mem_metrics["total_animals"]
    assert sql_metrics["available_count"] == mem_metrics["available_count"]
    assert sql_metrics["critical_stock_count"] == mem_metrics["critical_stock_count"]
    assert sql_fin.balance_cents > 0
    assert {"Estoque", "Financeiro"}.issubset({a.category for a in alerts})


def test_stock_create_edit_delete_with_image_and_accented_movement() -> None:
    """Test stock filter, square thumbnail upload, edit, delete, and Saída."""
    client = authenticated_client()

    resp_racao = client.get("/estoque/busca?categoria=Ração")
    assert resp_racao.status_code == 200
    assert "Ração Seca Cães Adultos" in resp_racao.text
    assert "Areia Sanitária" not in resp_racao.text

    stock_png = make_test_image(900, 700)
    create_resp = client.post(
        "/estoque/itens",
        data={
            "name": "Shampoo Neutro 5L",
            "category": "Higiene",
            "quantity": "4",
            "unit": "galões",
            "min_quantity": "2",
        },
        files={"imagem": ("shampoo.png", stock_png, "image/png")},
        follow_redirects=False,
    )
    assert create_resp.status_code == 303

    with SessionLocal() as db:
        shampoo = [i for i in list_stock(db) if i.name == "Shampoo Neutro 5L"][0]
        shampoo_id = shampoo.id
        shampoo_file = shampoo.image_filename

    img_resp = client.get(f"/media/estoque/{shampoo_id}")
    assert img_resp.status_code == 200
    assert img_resp.headers["content-type"] == "image/webp"
    with Image.open(io.BytesIO(img_resp.content)) as resized:
        assert resized.size == (512, 512)

    # Edit stock item
    edit_modal = client.get(f"/modais/editar-item-estoque/{shampoo_id}")
    assert edit_modal.status_code == 200
    assert "Shampoo Neutro 5L" in edit_modal.text

    edit_resp = client.post(
        f"/estoque/itens/{shampoo_id}/editar",
        data={
            "name": "Shampoo Neutro 10L",
            "category": "Higiene",
            "quantity": "6",
            "unit": "galões",
            "min_quantity": "2",
        },
        follow_redirects=False,
    )
    assert edit_resp.status_code == 303
    assert "Shampoo Neutro 10L" in client.get("/estoque").text

    # Delete stock item and confirm thumbnail is removed from disk
    assert shampoo_file is not None
    disk_path = UPLOAD_DIR / "stock" / shampoo_file
    assert disk_path.exists()
    del_resp = client.post(
        f"/estoque/itens/{shampoo_id}/excluir",
        follow_redirects=False,
    )
    assert del_resp.status_code == 303
    assert not disk_path.exists()

    # Entry and accented exit movements
    assert (
        client.post(
            "/estoque/movimentacao",
            data={"item_id": "2", "movement_type": "Entrada", "quantity": "5"},
            follow_redirects=False,
        ).status_code
        == 303
    )
    assert "7 sacos" in client.get("/estoque").text

    assert (
        client.post(
            "/estoque/movimentacao",
            data={"item_id": "2", "movement_type": "Saída", "quantity": "2"},
            follow_redirects=False,
        ).status_code
        == 303
    )
    assert "5 sacos" in client.get("/estoque").text


def test_financial_create_mark_paid_and_csv_formula_sanitization() -> None:
    """Create financial entry, pay pending bill, and verify CSV formula safety."""
    client = authenticated_client()

    create_resp = client.post(
        "/financeiro/lancamentos",
        data={
            "tx_type": "Entrada",
            "category": "Doação PIX",
            "description": "=CMD('calc') Doação teste",
            "amount": "350,50",
            "payment_method": "PIX",
            "status": "Pago",
            "animal_id": "1",
        },
        follow_redirects=False,
    )
    assert create_resp.status_code == 303
    assert "Doação teste" in client.get("/financeiro").text

    # Pay pending transaction #4 (seed pending clinic invoice)
    pay_resp = client.post(
        "/financeiro/lancamentos/4/pagar",
        follow_redirects=False,
    )
    assert pay_resp.status_code == 303

    csv_resp = client.get("/financeiro/exportar-csv")
    assert csv_resp.status_code == 200
    assert "'=CMD('calc') Doação teste" in csv_resp.text
