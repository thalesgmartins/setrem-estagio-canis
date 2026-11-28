"""Operational dashboard metrics and priority alerts computation."""

from dataclasses import dataclass

from setrem_estagio_canis.core.enums import (
    AnimalStatus,
    StockStatus,
    TransactionStatus,
    TransactionType,
)
from setrem_estagio_canis.database.models import Animal, FinancialTransaction, StockItem

_ADOPTABLE_STATUSES = {AnimalStatus.DISPONIVEL.value, "Disponivel para Adocao"}
_FOSTER_STATUSES = {AnimalStatus.LAR_TEMPORARIO.value, "Lar Temporario"}
_CRITICAL_STOCK_STATUSES = {StockStatus.CRITICO.value, "Estoque Critico"}
_EXPENSE_TYPES = {TransactionType.SAIDA.value, "Saida"}


@dataclass(frozen=True)
class OperationalAlert:
    """Priority operational alert displayed on the dashboard."""

    id: str
    title: str
    subtitle: str
    badge: str
    severity: str
    category: str
    action_label: str
    action_url: str
    use_htmx: bool = False


def calculate_metrics(animals: list[Animal], stock: list[StockItem]) -> dict[str, int]:
    """Calculate operational key indicators from in-memory animal and stock lists.

    Args:
        animals: List of Animal records.
        stock: List of StockItem records.

    Returns:
        Dictionary with aggregate KPI counts for the dashboard.
    """
    dogs = sum(1 for a in animals if a.species.lower() == "canina")
    cats = sum(1 for a in animals if a.species.lower() == "felina")
    in_foster = sum(
        1
        for a in animals
        if a.status in _FOSTER_STATUSES or a.temporary_home_id is not None
    )
    available = sum(1 for a in animals if a.status in _ADOPTABLE_STATUSES)
    adopted = sum(1 for a in animals if a.status == AnimalStatus.ADOTADO.value)
    critical_stock = sum(1 for s in stock if s.status in _CRITICAL_STOCK_STATUSES)

    return {
        "total_animals": len(animals),
        "dogs_count": dogs,
        "cats_count": cats,
        "available_count": available,
        "active_foster_homes": in_foster,
        "in_foster_count": in_foster,
        "critical_stock_count": critical_stock,
        "stock_alerts_count": critical_stock,
        "adoptions_count": adopted,
    }


def get_priority_alerts(
    stock: list[StockItem],
    transactions: list[FinancialTransaction] | None = None,
) -> list[OperationalAlert]:
    """Build operational alerts for low stock and pending clinic bills.

    Args:
        stock: Stock items (all or pre-filtered critical items).
        transactions: Financial transactions (all or pre-filtered pending expenses).

    Returns:
        Ordered list of OperationalAlert entries.
    """
    alerts: list[OperationalAlert] = []
    for item in stock:
        if item.status in _CRITICAL_STOCK_STATUSES:
            alerts.append(
                OperationalAlert(
                    id=f"stock-{item.id}",
                    title=item.name,
                    subtitle=(
                        f"Saldo: {item.quantity} {item.unit} "
                        f"(mínimo: {item.min_quantity} {item.unit})"
                    ),
                    badge="Estoque Baixo",
                    severity="critical",
                    category="Estoque",
                    action_label="Repor",
                    action_url="/estoque",
                )
            )

    for tx in transactions or []:
        if (
            tx.tx_type in _EXPENSE_TYPES
            and tx.status == TransactionStatus.PENDENTE.value
        ):
            alerts.append(
                OperationalAlert(
                    id=f"fin-{tx.id}",
                    title=tx.description,
                    subtitle=f"{tx.category} · {tx.amount_brl}",
                    badge="Conta Pendente",
                    severity="warning",
                    category="Financeiro",
                    action_label="Ver Financeiro",
                    action_url="/financeiro",
                )
            )
    return alerts
