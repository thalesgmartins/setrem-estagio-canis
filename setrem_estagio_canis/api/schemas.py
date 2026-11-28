"""Pydantic form schemas for validated HTTP requests (<= 5 params per handler)."""

from pydantic import BaseModel, Field, field_validator


def _empty_to_none(value: object) -> object:
    """Convert blank HTML form values into None for optional fields."""
    if isinstance(value, str) and not value.strip():
        return None
    return value


class AnimalForm(BaseModel):
    """Validated payload for creating or updating an animal."""

    name: str = Field(min_length=1, max_length=120)
    species: str = Field(min_length=1, max_length=40)
    size: str = Field(default="Médio", max_length=60)
    breed: str = Field(default="Sem Raça Definida", max_length=120)
    age_approx: str = Field(default="A avaliar", max_length=60)
    gender: str = Field(default="A avaliar", max_length=30)
    status: str = Field(default="Acolhido", max_length=60)
    location: str = Field(default="", max_length=200)
    temporary_home_id: int | None = None
    temperament: str = Field(default="", max_length=255)
    rescue_notes: str = Field(default="")
    neutered: str | None = None

    @field_validator("temporary_home_id", mode="before")
    @classmethod
    def _coerce_home_id(cls, value: object) -> object:
        return _empty_to_none(value)

    @property
    def is_neutered(self) -> bool:
        """Interpret HTML checkbox state ('on' / 'true') as boolean."""
        return (self.neutered or "").strip().lower() in {"on", "true", "1", "yes"}


class ClinicalEventForm(BaseModel):
    """Validated payload for logging a partner clinic consultation."""

    title: str = Field(min_length=1, max_length=180)
    veterinarian: str = Field(min_length=1, max_length=150)
    notes: str = Field(min_length=1)


class FosterHomeForm(BaseModel):
    """Validated payload for creating or updating a volunteer foster home."""

    volunteer_name: str = Field(min_length=1, max_length=150)
    contact: str = Field(min_length=1, max_length=60)
    neighborhood: str = Field(min_length=1, max_length=120)
    capacity: int = Field(default=1, ge=1, le=50)


class AdoptionForm(BaseModel):
    """Validated payload for registering a completed adoption."""

    animal_id: int = Field(ge=1)
    adopter_name: str = Field(min_length=1, max_length=180)
    adopter_cpf: str = Field(min_length=1, max_length=20)
    adopter_contact: str = Field(min_length=1, max_length=60)
    adopter_address: str = Field(min_length=1, max_length=255)


class AdoptionUpdateForm(BaseModel):
    """Validated payload for updating an existing adoption record."""

    adopter_name: str = Field(min_length=1, max_length=180)
    adopter_cpf: str = Field(min_length=1, max_length=20)
    adopter_contact: str = Field(min_length=1, max_length=60)
    adopter_address: str = Field(min_length=1, max_length=255)
    adoption_date: str = Field(default="", max_length=20)


class StockItemForm(BaseModel):
    """Validated payload for creating or updating a supply stock item."""

    name: str = Field(min_length=1, max_length=180)
    category: str = Field(min_length=1, max_length=60)
    quantity: int = Field(default=0, ge=0)
    unit: str = Field(default="un", min_length=1, max_length=40)
    min_quantity: int = Field(default=2, ge=0)


class StockMovementForm(BaseModel):
    """Validated payload for applying an inventory entry or exit."""

    item_id: int = Field(ge=1)
    movement_type: str = Field(min_length=1, max_length=30)
    quantity: int = Field(ge=1)


class FinancialEntryForm(BaseModel):
    """Validated payload for registering a financial income or expense."""

    tx_type: str = Field(min_length=1, max_length=20)
    category: str = Field(min_length=1, max_length=60)
    description: str = Field(min_length=1, max_length=255)
    amount: str = Field(min_length=1, max_length=30)
    payment_method: str = Field(default="PIX", max_length=40)
    status: str = Field(default="Pago", max_length=20)
    related_animal: str = Field(default="", max_length=120)
    animal_id: int | None = None

    @field_validator("animal_id", mode="before")
    @classmethod
    def _coerce_animal_id(cls, value: object) -> object:
        return _empty_to_none(value)
