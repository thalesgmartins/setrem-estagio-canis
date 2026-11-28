"""Database repositories and SQL-aggregated queries for the Laika system."""

import unicodedata
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, selectinload

from setrem_estagio_canis.api.schemas import (
    AdoptionForm,
    AdoptionUpdateForm,
    AnimalForm,
    ClinicalEventForm,
    FosterHomeForm,
    StockItemForm,
)
from setrem_estagio_canis.core.config import ADMIN_EMAILS
from setrem_estagio_canis.core.enums import (
    AnimalStatus,
    StockStatus,
    TransactionStatus,
    TransactionType,
    UserRole,
)
from setrem_estagio_canis.database.models import (
    AdoptionTerm,
    Animal,
    AnimalPhoto,
    ClinicalEvent,
    FinancialTransaction,
    StockItem,
    TemporaryHome,
    Usuario,
)

_ADOPTABLE_STATUSES = {AnimalStatus.DISPONIVEL.value, "Disponivel para Adocao"}
_FOSTER_STATUSES = {AnimalStatus.LAR_TEMPORARIO.value, "Lar Temporario"}
_CRITICAL_STOCK_STATUSES = {StockStatus.CRITICO.value, "Estoque Critico"}
_EXPENSE_TYPES = {TransactionType.SAIDA.value, "Saida"}


def _fold(text: str) -> str:
    """Normalize accents and case for accent-insensitive comparisons."""
    normalized = unicodedata.normalize("NFKD", text.strip().lower())
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def parse_br_date(raw: str | None) -> date:
    """Parse DD/MM/YYYY or YYYY-MM-DD text into a date (defaults to today)."""
    text = (raw or "").strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return date.today()


@dataclass(frozen=True)
class FinancialSummary:
    """Aggregated financial balance for the NGO."""

    total_income_cents: int
    total_expense_cents: int
    pending_expense_cents: int
    balance_cents: int

    @staticmethod
    def format_brl(cents: int) -> str:
        """Format an integer amount in cents to BRL string."""
        sign = "-" if cents < 0 else ""
        reais = abs(cents) / 100
        formatted = (
            f"{reais:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        )
        return f"{sign}R$ {formatted}"

    @property
    def total_income_brl(self) -> str:
        """Formatted total income in BRL."""
        return self.format_brl(self.total_income_cents)

    @property
    def total_expense_brl(self) -> str:
        """Formatted total expenses in BRL."""
        return self.format_brl(self.total_expense_cents)

    @property
    def pending_expense_brl(self) -> str:
        """Formatted pending expenses in BRL."""
        return self.format_brl(self.pending_expense_cents)

    @property
    def balance_brl(self) -> str:
        """Formatted net balance in BRL."""
        return self.format_brl(self.balance_cents)


# ---------------------------------------------------------------------------
# Users & Access Control
# ---------------------------------------------------------------------------


def get_user_by_id(db: Session, user_id: int) -> Usuario | None:
    """Retrieve a user by primary key."""
    return db.get(Usuario, user_id)


def get_user_by_email(db: Session, email: str) -> Usuario | None:
    """Retrieve a user by normalized lowercase email."""
    return db.scalar(select(Usuario).where(Usuario.email == email.strip().lower()))


def list_users(db: Session) -> list[Usuario]:
    """List all registered users ordered with pending accounts first."""
    users = list(db.scalars(select(Usuario).order_by(Usuario.id.asc())).all())
    order = {
        UserRole.PENDENTE.value: 0,
        UserRole.ADMIN.value: 1,
        UserRole.VOLUNTARIO.value: 2,
    }
    return sorted(users, key=lambda u: (order.get(u.role, 3), not u.ativo, u.nome))


def create_or_update_google_user(
    db: Session,
    google_sub: str,
    email: str,
    nome: str,
    avatar_url: str | None = None,
) -> Usuario:
    """Resolve a Google OAuth login against existing or pre-registered accounts."""
    normalized_email = email.strip().lower()
    user = db.scalar(select(Usuario).where(Usuario.google_sub == google_sub))
    if user is None:
        user = get_user_by_email(db, normalized_email)

    if user is not None:
        user.google_sub = google_sub
        if nome and (not user.nome or user.nome == normalized_email.split("@")[0]):
            user.nome = nome
        if avatar_url:
            user.avatar_url = avatar_url
        if normalized_email in ADMIN_EMAILS:
            user.role = UserRole.ADMIN.value
            user.ativo = True
        db.commit()
        db.refresh(user)
        return user

    initial_role = (
        UserRole.ADMIN.value
        if normalized_email in ADMIN_EMAILS
        else UserRole.PENDENTE.value
    )
    user = Usuario(
        nome=nome or normalized_email.split("@")[0],
        email=normalized_email,
        google_sub=google_sub,
        avatar_url=avatar_url,
        role=initial_role,
        ativo=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def preregister_user(
    db: Session,
    nome: str,
    email: str,
    role: str = UserRole.VOLUNTARIO.value,
) -> Usuario:
    """Pre-register or update an authorized volunteer/admin email."""
    normalized_email = email.strip().lower()
    valid_roles = {r.value for r in UserRole}
    valid_role = role if role in valid_roles else UserRole.VOLUNTARIO.value
    existing = get_user_by_email(db, normalized_email)
    if existing is not None:
        existing.nome = nome.strip() or existing.nome
        existing.role = valid_role
        existing.ativo = True
        db.commit()
        db.refresh(existing)
        return existing

    user = Usuario(
        nome=nome.strip() or normalized_email.split("@")[0],
        email=normalized_email,
        role=valid_role,
        ativo=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def update_user_role(db: Session, user_id: int, role: str) -> Usuario | None:
    """Update a user's access role ('admin', 'voluntario', or 'pendente')."""
    if role not in {r.value for r in UserRole}:
        return None
    user = get_user_by_id(db, user_id)
    if user is None:
        return None
    user.role = role
    if role in {UserRole.ADMIN.value, UserRole.VOLUNTARIO.value}:
        user.ativo = True
    db.commit()
    db.refresh(user)
    return user


def toggle_user_active(db: Session, user_id: int) -> Usuario | None:
    """Toggle active status for a user account."""
    user = get_user_by_id(db, user_id)
    if user is None:
        return None
    user.ativo = not user.ativo
    db.commit()
    db.refresh(user)
    return user


def update_user_profile(
    db: Session,
    user: Usuario,
    nome: str | None = None,
    tema: str | None = None,
) -> Usuario:
    """Update a user's display name and UI theme preference."""
    if nome is not None and nome.strip():
        user.nome = nome.strip()
    if tema in {"dark", "light"}:
        user.tema = tema
    db.commit()
    db.refresh(user)
    return user


# ---------------------------------------------------------------------------
# Dashboard SQL Aggregations (O(1) Memory)
# ---------------------------------------------------------------------------


def get_dashboard_metrics_sql(db: Session) -> dict[str, int]:
    """Compute dashboard animal, foster, and critical stock counts directly in SQL."""
    animal_row = db.execute(
        select(
            func.count(Animal.id),
            func.sum(case((func.lower(Animal.species) == "canina", 1), else_=0)),
            func.sum(case((func.lower(Animal.species) == "felina", 1), else_=0)),
            func.sum(
                case(
                    (
                        (Animal.status.in_(_FOSTER_STATUSES))
                        | (Animal.temporary_home_id.is_not(None)),
                        1,
                    ),
                    else_=0,
                )
            ),
            func.sum(case((Animal.status.in_(_ADOPTABLE_STATUSES), 1), else_=0)),
            func.sum(case((Animal.status == AnimalStatus.ADOTADO.value, 1), else_=0)),
        )
    ).one()

    critical_stock = (
        db.scalar(
            select(func.count(StockItem.id)).where(
                StockItem.status.in_(_CRITICAL_STOCK_STATUSES)
            )
        )
        or 0
    )
    foster_homes_count = db.scalar(select(func.count(TemporaryHome.id))) or 0

    in_foster = int(animal_row[3] or 0)
    return {
        "total_animals": int(animal_row[0] or 0),
        "dogs_count": int(animal_row[1] or 0),
        "cats_count": int(animal_row[2] or 0),
        "in_foster_count": in_foster,
        "active_foster_homes": in_foster,
        "available_count": int(animal_row[4] or 0),
        "adoptions_count": int(animal_row[5] or 0),
        "critical_stock_count": int(critical_stock),
        "stock_alerts_count": int(critical_stock),
        "foster_homes_count": int(foster_homes_count),
    }


def get_financial_summary_sql(db: Session) -> FinancialSummary:
    """Compute financial totals directly in SQL without loading full ledger."""
    row = db.execute(
        select(
            func.coalesce(
                func.sum(
                    case(
                        (
                            (FinancialTransaction.tx_type == TransactionType.ENTRADA)
                            & (FinancialTransaction.status == TransactionStatus.PAGO),
                            FinancialTransaction.amount_cents,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (FinancialTransaction.tx_type.in_(_EXPENSE_TYPES))
                            & (FinancialTransaction.status == TransactionStatus.PAGO),
                            FinancialTransaction.amount_cents,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (FinancialTransaction.tx_type.in_(_EXPENSE_TYPES))
                            & (
                                FinancialTransaction.status
                                == TransactionStatus.PENDENTE
                            ),
                            FinancialTransaction.amount_cents,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        )
    ).one()
    income = int(row[0] or 0)
    expense = int(row[1] or 0)
    pending = int(row[2] or 0)
    return FinancialSummary(
        total_income_cents=income,
        total_expense_cents=expense,
        pending_expense_cents=pending,
        balance_cents=income - expense,
    )


# ---------------------------------------------------------------------------
# Animals & Photos
# ---------------------------------------------------------------------------


def _resolve_foster_link(
    db: Session,
    temporary_home_id: int | None,
    location: str,
) -> tuple[int | None, str]:
    """Resolve optional foster home FK and normalized display location text."""
    if temporary_home_id is not None:
        home = db.get(TemporaryHome, temporary_home_id)
        if home is not None:
            return home.id, home.display_label

    cleaned_loc = location.strip()
    if cleaned_loc:
        for home in db.scalars(select(TemporaryHome)).all():
            if cleaned_loc.lower() == home.display_label.lower() or (
                home.volunteer_name.lower() in cleaned_loc.lower()
            ):
                return home.id, home.display_label
    return None, cleaned_loc or "Não informada"


def list_recent_animals(db: Session, limit: int = 5) -> list[Animal]:
    """Return the most recently added animals with photos and foster home."""
    stmt = (
        select(Animal)
        .options(selectinload(Animal.photos), selectinload(Animal.temporary_home))
        .order_by(Animal.id.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def list_animals(
    db: Session,
    query: str = "",
    status_filter: str = "",
    limit: int | None = None,
) -> list[Animal]:
    """List animals with photos and foster home eagerly loaded."""
    stmt = (
        select(Animal)
        .options(selectinload(Animal.photos), selectinload(Animal.temporary_home))
        .order_by(Animal.id.asc())
    )
    animals = list(db.scalars(stmt).all())
    q = _fold(query)
    st = _fold(status_filter)

    if q or st:
        animals = [
            a
            for a in animals
            if (
                not q
                or q in _fold(a.name)
                or q in _fold(a.breed)
                or q in _fold(a.species)
                or q in _fold(a.display_location)
                or q in _fold(a.microchip)
            )
            and (not st or _fold(a.status) == st)
        ]

    return animals[:limit] if limit is not None else animals


def list_adoptable_animals(
    db: Session,
    species: str = "",
    size: str = "",
) -> list[Animal]:
    """List animals publicly available for adoption."""
    stmt = (
        select(Animal)
        .where(Animal.status.in_(_ADOPTABLE_STATUSES))
        .options(selectinload(Animal.photos))
        .order_by(Animal.id.asc())
    )
    animals = list(db.scalars(stmt).all())
    sp = _fold(species)
    sz = _fold(size)
    return [
        a
        for a in animals
        if (not sp or _fold(a.species) == sp)
        and (not sz or _fold(a.size_category) == sz)
    ]


def get_animal_by_id(db: Session, animal_id: int) -> Animal | None:
    """Retrieve a single animal with photos, foster home, and clinical events."""
    stmt = (
        select(Animal)
        .where(Animal.id == animal_id)
        .options(
            selectinload(Animal.photos),
            selectinload(Animal.temporary_home),
            selectinload(Animal.clinical_events),
        )
    )
    return db.scalar(stmt)


def create_animal(db: Session, form: AnimalForm) -> Animal:
    """Persist a newly rescued animal from a validated AnimalForm."""
    home_id, resolved_location = _resolve_foster_link(
        db, form.temporary_home_id, form.location
    )
    animal = Animal(
        name=form.name.strip(),
        species=form.species.strip(),
        breed=form.breed.strip() or "Sem Raça Definida",
        size=form.size.strip() or "Médio",
        age_approx=form.age_approx.strip() or "A avaliar",
        gender=form.gender.strip() or "A avaliar",
        status=form.status.strip() or AnimalStatus.ACOLHIDO.value,
        intake_date=date.today(),
        neutered=form.is_neutered,
        location=resolved_location,
        temporary_home_id=home_id,
        microchip="",
        rescue_notes=form.rescue_notes.strip(),
        temperament=form.temperament.strip() or "Em avaliação comportamental.",
        foster_history_text=(
            f"{date.today().strftime('%d/%m/%Y')} - Entrada: {resolved_location}"
        ),
    )
    db.add(animal)
    db.commit()
    db.refresh(animal)
    return animal


def update_animal(db: Session, animal_id: int, form: AnimalForm) -> Animal | None:
    """Update editable fields of an existing animal and log location changes."""
    animal = get_animal_by_id(db, animal_id)
    if animal is None:
        return None

    old_location = animal.display_location
    home_id, resolved_location = _resolve_foster_link(
        db, form.temporary_home_id, form.location
    )

    animal.name = form.name.strip()
    animal.species = form.species.strip()
    animal.breed = form.breed.strip() or "Sem Raça Definida"
    animal.size = form.size.strip() or "Médio"
    animal.age_approx = form.age_approx.strip() or "A avaliar"
    animal.gender = form.gender.strip() or "A avaliar"
    animal.status = form.status.strip() or animal.status
    animal.neutered = form.is_neutered
    animal.temperament = form.temperament.strip()
    animal.rescue_notes = form.rescue_notes.strip()
    animal.temporary_home_id = (
        None if animal.status == AnimalStatus.ADOTADO.value else home_id
    )
    animal.location = resolved_location

    if resolved_location != old_location and resolved_location:
        today_br = date.today().strftime("%d/%m/%Y")
        history_line = f"{today_br} - Transferido para: {resolved_location}"
        animal.foster_history_text = (
            f"{history_line}\n{animal.foster_history_text}"
            if animal.foster_history_text
            else history_line
        )

    db.commit()
    db.refresh(animal)
    return animal


def delete_animal(db: Session, animal_id: int) -> list[str] | None:
    """Delete an animal record and return photo filenames for disk cleanup."""
    animal = get_animal_by_id(db, animal_id)
    if animal is None:
        return None
    photo_filenames = [photo.filename for photo in animal.photos]
    db.delete(animal)
    db.commit()
    return photo_filenames


def add_animal_photo(
    db: Session,
    animal_id: int,
    filename: str,
    is_primary: bool = False,
) -> AnimalPhoto:
    """Attach a downscaled photo record to an animal."""
    existing_count = (
        db.scalar(
            select(func.count(AnimalPhoto.id)).where(AnimalPhoto.animal_id == animal_id)
        )
        or 0
    )
    photo = AnimalPhoto(
        animal_id=animal_id,
        filename=filename,
        is_primary=is_primary or existing_count == 0,
    )
    db.add(photo)
    db.commit()
    db.refresh(photo)
    return photo


def get_animal_photo_by_id(db: Session, photo_id: int) -> AnimalPhoto | None:
    """Retrieve a single animal photo record by ID."""
    return db.get(AnimalPhoto, photo_id)


def set_primary_animal_photo(db: Session, animal_id: int, photo_id: int) -> bool:
    """Mark one photo as the primary cover photo for an animal."""
    photos = list(
        db.scalars(select(AnimalPhoto).where(AnimalPhoto.animal_id == animal_id)).all()
    )
    found = False
    for photo in photos:
        if photo.id == photo_id:
            photo.is_primary = True
            found = True
        else:
            photo.is_primary = False
    if found:
        db.commit()
    return found


def delete_animal_photo(db: Session, animal_id: int, photo_id: int) -> str | None:
    """Delete a photo record and return its filename for disk cleanup."""
    photo = db.get(AnimalPhoto, photo_id)
    if photo is None or photo.animal_id != animal_id:
        return None
    filename = photo.filename
    was_primary = photo.is_primary
    db.delete(photo)
    db.commit()

    if was_primary:
        remaining = db.scalar(
            select(AnimalPhoto)
            .where(AnimalPhoto.animal_id == animal_id)
            .order_by(AnimalPhoto.id.asc())
        )
        if remaining is not None:
            remaining.is_primary = True
            db.commit()
    return filename


def add_clinical_event(
    db: Session,
    animal_id: int,
    form: ClinicalEventForm,
) -> ClinicalEvent | None:
    """Append a partner veterinary visit note to an animal's record."""
    if db.get(Animal, animal_id) is None:
        return None
    event = ClinicalEvent(
        animal_id=animal_id,
        event_date=date.today(),
        title=form.title.strip(),
        category="Atendimento",
        veterinarian=form.veterinarian.strip(),
        notes=form.notes.strip(),
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


# ---------------------------------------------------------------------------
# Stock & Supplies
# ---------------------------------------------------------------------------


def list_stock(
    db: Session,
    category: str = "",
    query: str = "",
    limit: int | None = None,
) -> list[StockItem]:
    """List inventory items with optional accent-insensitive filters."""
    items = list(db.scalars(select(StockItem).order_by(StockItem.id.asc())).all())
    selected_cat = _fold(category)
    q = _fold(query)

    if selected_cat or q:
        items = [
            item
            for item in items
            if (not selected_cat or _fold(item.category) == selected_cat)
            and (
                not q
                or q in _fold(item.name)
                or q in _fold(item.category)
                or q in _fold(item.lot_number)
            )
        ]

    return items[:limit] if limit is not None else items


def list_critical_stock(db: Session) -> list[StockItem]:
    """Return only stock items currently at or below minimum threshold."""
    stmt = (
        select(StockItem)
        .where(StockItem.status.in_(_CRITICAL_STOCK_STATUSES))
        .order_by(StockItem.id.asc())
    )
    return list(db.scalars(stmt).all())


def get_stock_item_by_id(db: Session, item_id: int) -> StockItem | None:
    """Retrieve a single stock item by primary key."""
    return db.get(StockItem, item_id)


def _compute_stock_status(quantity: int, min_quantity: int) -> str:
    """Compute canonical stock status from current quantity and threshold."""
    if quantity <= min_quantity:
        return StockStatus.CRITICO.value
    return StockStatus.NORMAL.value


def create_stock_item(
    db: Session,
    form: StockItemForm,
    image_filename: str | None = None,
) -> StockItem:
    """Create a new supply item in NGO inventory."""
    qty = max(0, form.quantity)
    min_qty = max(0, form.min_quantity)
    item = StockItem(
        name=form.name.strip(),
        category=form.category.strip(),
        quantity=qty,
        unit=form.unit.strip() or "un",
        lot_number="—",
        expiration_date="—",
        min_quantity=min_qty,
        status=_compute_stock_status(qty, min_qty),
        image_filename=image_filename,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_stock_item(
    db: Session,
    item_id: int,
    form: StockItemForm,
    new_image_filename: str | None = None,
) -> tuple[StockItem | None, str | None]:
    """Update a stock item and return (updated_item, replaced_old_image_filename)."""
    item = db.get(StockItem, item_id)
    if item is None:
        return None, None

    replaced_image: str | None = None
    item.name = form.name.strip()
    item.category = form.category.strip()
    item.quantity = max(0, form.quantity)
    item.unit = form.unit.strip() or "un"
    item.min_quantity = max(0, form.min_quantity)
    item.status = _compute_stock_status(item.quantity, item.min_quantity)

    if new_image_filename is not None:
        replaced_image = item.image_filename
        item.image_filename = new_image_filename

    db.commit()
    db.refresh(item)
    return item, replaced_image


def delete_stock_item(db: Session, item_id: int) -> tuple[bool, str | None]:
    """Delete a stock item and return (deleted, image_filename_for_cleanup)."""
    item = db.get(StockItem, item_id)
    if item is None:
        return False, None
    old_image = item.image_filename
    db.delete(item)
    db.commit()
    return True, old_image


def register_stock_movement(
    db: Session,
    item_id: int,
    movement_type: str,
    quantity: int,
) -> StockItem | None:
    """Apply an entry or exit movement to a stock item and recalculate status."""
    item = db.get(StockItem, item_id)
    if item is None:
        return None

    delta = abs(quantity)
    if _fold(movement_type).startswith("saida"):
        item.quantity = max(0, item.quantity - delta)
    else:
        item.quantity += delta

    item.status = _compute_stock_status(item.quantity, item.min_quantity)
    db.commit()
    db.refresh(item)
    return item


# ---------------------------------------------------------------------------
# Foster Homes & Adoptions
# ---------------------------------------------------------------------------


def list_temporary_homes(db: Session) -> list[TemporaryHome]:
    """List registered volunteer foster homes with hosted animals eagerly loaded."""
    stmt = (
        select(TemporaryHome)
        .options(selectinload(TemporaryHome.animals))
        .order_by(TemporaryHome.id.asc())
    )
    return list(db.scalars(stmt).all())


def get_temporary_home_by_id(db: Session, home_id: int) -> TemporaryHome | None:
    """Retrieve a single volunteer foster home by ID."""
    return db.get(TemporaryHome, home_id)


def create_temporary_home(db: Session, form: FosterHomeForm) -> TemporaryHome:
    """Register a new volunteer foster home."""
    home = TemporaryHome(
        volunteer_name=form.volunteer_name.strip(),
        contact=form.contact.strip(),
        neighborhood=form.neighborhood.strip(),
        capacity=max(1, form.capacity),
    )
    db.add(home)
    db.commit()
    db.refresh(home)
    return home


def update_temporary_home(
    db: Session,
    home_id: int,
    form: FosterHomeForm,
) -> TemporaryHome | None:
    """Update an existing volunteer foster home and sync linked animal labels."""
    home = db.get(TemporaryHome, home_id)
    if home is None:
        return None
    home.volunteer_name = form.volunteer_name.strip()
    home.contact = form.contact.strip()
    home.neighborhood = form.neighborhood.strip()
    home.capacity = max(1, form.capacity)

    linked_animals = list(
        db.scalars(select(Animal).where(Animal.temporary_home_id == home.id)).all()
    )
    for animal in linked_animals:
        animal.location = home.display_label

    db.commit()
    db.refresh(home)
    return home


def delete_temporary_home(db: Session, home_id: int) -> bool:
    """Delete a volunteer foster home by ID."""
    home = db.get(TemporaryHome, home_id)
    if home is None:
        return False
    db.delete(home)
    db.commit()
    return True


def list_adoptions(db: Session) -> list[AdoptionTerm]:
    """List recorded adoptions ordered from most recent to oldest."""
    stmt = select(AdoptionTerm).order_by(
        AdoptionTerm.adoption_date.desc(), AdoptionTerm.id.desc()
    )
    return list(db.scalars(stmt).all())


def get_adoption_by_id(db: Session, adoption_id: int) -> AdoptionTerm | None:
    """Retrieve a single adoption record by ID."""
    return db.get(AdoptionTerm, adoption_id)


def create_adoption_record(
    db: Session,
    form: AdoptionForm,
) -> AdoptionTerm | None:
    """Register an adoption, link animal_id, and mark the animal as Adopted."""
    animal = db.get(Animal, form.animal_id)
    if animal is None:
        return None
    term = AdoptionTerm(
        animal_id=animal.id,
        adopter_name=form.adopter_name.strip(),
        adopter_cpf=form.adopter_cpf.strip(),
        adopter_contact=form.adopter_contact.strip(),
        adopter_address=form.adopter_address.strip(),
        animal_name=animal.name,
        animal_species=animal.species,
        adoption_date=date.today(),
        status="Concluída",
    )
    animal.status = AnimalStatus.ADOTADO.value
    animal.temporary_home_id = None
    animal.location = f"Adotado - {form.adopter_name.strip()}"
    db.add(term)
    db.commit()
    db.refresh(term)
    return term


def update_adoption_record(
    db: Session,
    adoption_id: int,
    form: AdoptionUpdateForm,
) -> AdoptionTerm | None:
    """Update an existing adoption record."""
    term = db.get(AdoptionTerm, adoption_id)
    if term is None:
        return None
    term.adopter_name = form.adopter_name.strip()
    term.adopter_cpf = form.adopter_cpf.strip()
    term.adopter_contact = form.adopter_contact.strip()
    term.adopter_address = form.adopter_address.strip()
    if form.adoption_date.strip():
        term.adoption_date = parse_br_date(form.adoption_date)
    db.commit()
    db.refresh(term)
    return term


def delete_adoption_record(db: Session, adoption_id: int) -> bool:
    """Delete an adoption record and restore linked animal status if still Adopted."""
    term = db.get(AdoptionTerm, adoption_id)
    if term is None:
        return False
    if term.animal_id is not None:
        animal = db.get(Animal, term.animal_id)
        if animal is not None and animal.status == AnimalStatus.ADOTADO.value:
            animal.status = AnimalStatus.ACOLHIDO.value
            animal.location = "Não informada"
    db.delete(term)
    db.commit()
    return True


# ---------------------------------------------------------------------------
# Financial Module
# ---------------------------------------------------------------------------


def list_financial_transactions(
    db: Session,
    tx_type: str = "",
    category: str = "",
) -> list[FinancialTransaction]:
    """List financial transactions with optional accent-insensitive filters."""
    stmt = select(FinancialTransaction).order_by(
        FinancialTransaction.tx_date.desc(), FinancialTransaction.id.desc()
    )
    items = list(db.scalars(stmt).all())
    t_filter = _fold(tx_type)
    c_filter = _fold(category)

    if not t_filter and not c_filter:
        return items

    return [
        tx
        for tx in items
        if (not t_filter or _fold(tx.tx_type) == t_filter)
        and (not c_filter or _fold(tx.category) == c_filter)
    ]


def list_pending_expenses(db: Session) -> list[FinancialTransaction]:
    """Return pending expense transactions for dashboard alerts."""
    stmt = (
        select(FinancialTransaction)
        .where(
            FinancialTransaction.tx_type.in_(_EXPENSE_TYPES),
            FinancialTransaction.status == TransactionStatus.PENDENTE.value,
        )
        .order_by(FinancialTransaction.tx_date.desc(), FinancialTransaction.id.desc())
    )
    return list(db.scalars(stmt).all())


def calculate_financial_summary(
    transactions: list[FinancialTransaction],
) -> FinancialSummary:
    """Compute total income, paid expenses, pending expenses, and net balance."""
    income = sum(
        tx.amount_cents
        for tx in transactions
        if tx.tx_type == TransactionType.ENTRADA.value
        and tx.status == TransactionStatus.PAGO.value
    )
    expense = sum(
        tx.amount_cents
        for tx in transactions
        if tx.tx_type in _EXPENSE_TYPES and tx.status == TransactionStatus.PAGO.value
    )
    pending = sum(
        tx.amount_cents
        for tx in transactions
        if tx.tx_type in _EXPENSE_TYPES
        and tx.status == TransactionStatus.PENDENTE.value
    )
    return FinancialSummary(
        total_income_cents=income,
        total_expense_cents=expense,
        pending_expense_cents=pending,
        balance_cents=income - expense,
    )


def create_financial_transaction(
    db: Session,
    tx: FinancialTransaction,
) -> FinancialTransaction:
    """Persist a new financial transaction."""
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return tx


def mark_transaction_paid(db: Session, tx_id: int) -> FinancialTransaction | None:
    """Mark a pending financial transaction as paid."""
    tx = db.get(FinancialTransaction, tx_id)
    if tx is None:
        return None
    tx.status = TransactionStatus.PAGO.value
    db.commit()
    db.refresh(tx)
    return tx
