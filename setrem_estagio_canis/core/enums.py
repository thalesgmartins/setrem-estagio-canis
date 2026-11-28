"""Canonical string enums shared across models, repositories, and routes."""

from enum import Enum


class _StrEnum(str, Enum):
    """Python 3.10+ compatible string enum base."""

    def __str__(self) -> str:
        return str(self.value)


class UserRole(_StrEnum):
    """Access control roles for authenticated Laika users."""

    ADMIN = "admin"
    VOLUNTARIO = "voluntario"
    PENDENTE = "pendente"


class AnimalStatus(_StrEnum):
    """Operational lifecycle status for rescued animals."""

    ACOLHIDO = "Acolhido"
    LAR_TEMPORARIO = "Lar Temporário"
    EM_TRATAMENTO = "Em Tratamento"
    DISPONIVEL = "Disponível para Adoção"
    ADOTADO = "Adotado"


class StockStatus(_StrEnum):
    """Inventory threshold health status."""

    NORMAL = "Normal"
    CRITICO = "Estoque Crítico"


class TransactionType(_StrEnum):
    """Direction of a financial ledger entry."""

    ENTRADA = "Entrada"
    SAIDA = "Saída"


class TransactionStatus(_StrEnum):
    """Settlement state of a financial transaction."""

    PAGO = "Pago"
    PENDENTE = "Pendente"
