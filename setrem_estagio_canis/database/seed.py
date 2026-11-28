"""Idempotent demo seed data for local development and automated tests."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from setrem_estagio_canis.core.enums import (
    AnimalStatus,
    StockStatus,
    TransactionStatus,
    TransactionType,
    UserRole,
)
from setrem_estagio_canis.core.security import hash_password
from setrem_estagio_canis.database.models import (
    AdoptionTerm,
    Animal,
    ClinicalEvent,
    FinancialTransaction,
    StockItem,
    TemporaryHome,
    Usuario,
)


def seed_initial_data(db: Session) -> None:
    """Populate initial demo NGO data when the database tables are empty.

    Args:
        db: Active SQLAlchemy session.
    """
    if db.scalar(select(Usuario.id).limit(1)) is None:
        db.add_all(
            [
                Usuario(
                    nome="Coordenação Patas e Pelos",
                    email="coordenacao@patasepelos.org.br",
                    senha_hash=hash_password("prototipo2026"),
                    role=UserRole.ADMIN.value,
                    ativo=True,
                ),
                Usuario(
                    nome="Lúcia Schmidt",
                    email="lucia.voluntaria@patasepelos.org.br",
                    senha_hash=hash_password("voluntario2026"),
                    role=UserRole.VOLUNTARIO.value,
                    ativo=True,
                ),
            ]
        )
        db.commit()

    homes: list[TemporaryHome] = []
    if db.scalar(select(TemporaryHome.id).limit(1)) is None:
        homes = _seed_temporary_homes(db)

    if db.scalar(select(Animal.id).limit(1)) is None:
        _seed_animals_and_adoptions(db, homes)

    if db.scalar(select(StockItem.id).limit(1)) is None:
        _seed_stock(db)

    if db.scalar(select(FinancialTransaction.id).limit(1)) is None:
        _seed_financial(db)


def _seed_temporary_homes(db: Session) -> list[TemporaryHome]:
    """Insert initial volunteer foster homes."""
    homes = [
        TemporaryHome(
            volunteer_name="Lúcia Schmidt",
            contact="(55) 99611-2233",
            neighborhood="Centro",
            capacity=2,
        ),
        TemporaryHome(
            volunteer_name="Carlos Eduardo Silveira",
            contact="(55) 98144-5566",
            neighborhood="Vila Campina",
            capacity=3,
        ),
        TemporaryHome(
            volunteer_name="Mariana Weber",
            contact="(55) 99922-7788",
            neighborhood="Bela União",
            capacity=1,
        ),
    ]
    db.add_all(homes)
    db.commit()
    for home in homes:
        db.refresh(home)
    return homes


def _seed_animals_and_adoptions(db: Session, homes: list[TemporaryHome]) -> None:
    """Insert initial animals, clinical visit notes, and sample adoption."""
    lucia_home = homes[0] if homes else None

    pipoca = Animal(
        name="Pipoca",
        species="Canina",
        breed="Sem Raça Definida",
        size="Médio",
        age_approx="2 anos",
        gender="Fêmea",
        status=AnimalStatus.EM_TRATAMENTO.value,
        intake_date=date(2026, 8, 12),
        neutered=True,
        location="Clínica Veterinária Parceira",
        microchip="90011800294101",
        rescue_notes=(
            "Resgatada com fratura na pata traseira direita no Bairro Bela União."
        ),
        temperament="Carinhosa e tranquila, em recuperação ortopédica.",
        foster_history_text=(
            "12/08/2026 - Atual: Internação e recuperação na Clínica Parceira."
        ),
        clinical_events=[
            ClinicalEvent(
                event_date=date(2026, 8, 12),
                title="Triagem inicial de resgate",
                category="Triagem",
                veterinarian="Dra. Camila Ferreira (CRMV-RS 14820)",
                notes="Radiografia confirmou fratura fechada em fêmur direito.",
            ),
            ClinicalEvent(
                event_date=date(2026, 9, 24),
                title="Reavaliação pós-operatória ortopédica",
                category="Consulta",
                veterinarian="Dra. Camila Ferreira (CRMV-RS 14820)",
                notes="Cicatrização adequada.",
            ),
        ],
    )

    thor = Animal(
        name="Thor",
        species="Canina",
        breed="Mix Labrador",
        size="Grande",
        age_approx="3 anos",
        gender="Macho",
        status=AnimalStatus.LAR_TEMPORARIO.value,
        intake_date=date(2026, 6, 5),
        neutered=True,
        location=lucia_home.display_label if lucia_home else "Lúcia Schmidt (Centro)",
        temporary_home_id=lucia_home.id if lucia_home else None,
        microchip="90011800294102",
        rescue_notes="Encontrado abandonado na ERS-342. Muito dócil com crianças.",
        temperament="Muito dócil, brincalhão e sociável com crianças e cães.",
        foster_history_text="15/06/2026 - Atual: Lar Temporário de Lúcia Schmidt.",
        clinical_events=[
            ClinicalEvent(
                event_date=date(2026, 7, 22),
                title="Alta dermatológica",
                category="Consulta",
                veterinarian="Dra. Camila Ferreira (CRMV-RS 14820)",
                notes="Pele totalmente recuperada.",
            ),
        ],
    )

    mel = Animal(
        name="Mel",
        species="Felina",
        breed="Siamês Mestiço",
        size="Pequeno",
        age_approx="8 meses",
        gender="Fêmea",
        status=AnimalStatus.ACOLHIDO.value,
        intake_date=date(2026, 9, 20),
        neutered=False,
        location="Acolhimento inicial",
        microchip="90011800294103",
        rescue_notes="Ninhada resgatada em terreno baldio. Castração agendada.",
        temperament="Curiosa, calma e adaptada à caixa de areia.",
        foster_history_text="20/09/2026 - Entrada.",
    )

    barao = Animal(
        name="Barão",
        species="Canina",
        breed="Pastor Alemão Mestiço",
        size="Grande",
        age_approx="5 anos",
        gender="Macho",
        status=AnimalStatus.DISPONIVEL.value,
        intake_date=date(2026, 3, 14),
        neutered=True,
        location="Lar parceiro",
        microchip="90011800294104",
        rescue_notes="Resgate em situação de maus-tratos. Plenamente recuperado.",
        temperament="Protetor, equilibrado e ideal para pátio amplo e cercado.",
        foster_history_text="14/03/2026 - Entrada.",
    )

    luna = Animal(
        name="Luna",
        species="Felina",
        breed="Frajola",
        size="Pequeno",
        age_approx="1 ano",
        gender="Fêmea",
        status=AnimalStatus.ADOTADO.value,
        intake_date=date(2026, 5, 10),
        neutered=True,
        location="Adotada - Ana Paula de Souza",
        microchip="90011800294105",
        rescue_notes="Adoção concluída em setembro. Pós-adoção ativo.",
        temperament="Dócil e apegada a pessoas.",
        foster_history_text="15/09/2026 - Adotada por Ana Paula de Souza.",
    )

    amora = Animal(
        name="Amora",
        species="Felina",
        breed="Tigrada",
        size="Pequeno",
        age_approx="1 ano e 4 meses",
        gender="Fêmea",
        status=AnimalStatus.DISPONIVEL.value,
        intake_date=date(2026, 7, 2),
        neutered=True,
        location="Lar parceiro",
        microchip="90011800294106",
        rescue_notes="Resgatada filhote perto da rodoviária. Saudável e castrada.",
        temperament="Muito carinhosa, se dá bem com outros gatos e apartamento.",
        foster_history_text="02/07/2026 - Entrada.",
    )

    db.add_all([pipoca, thor, mel, barao, luna, amora])
    db.commit()
    db.refresh(luna)

    if db.scalar(select(AdoptionTerm.id).limit(1)) is None:
        db.add(
            AdoptionTerm(
                animal_id=luna.id,
                adopter_name="Ana Paula de Souza",
                adopter_cpf="987.654.321-00",
                adopter_contact="(55) 99188-4455",
                adopter_address="Rua Uruguai, 450 - Horizontina/RS",
                animal_name=luna.name,
                animal_species=luna.species,
                adoption_date=date(2026, 9, 15),
                status="Concluída",
            )
        )
        db.commit()


def _seed_stock(db: Session) -> None:
    """Insert initial NGO supplies (food, litter, hygiene, and accessories)."""
    db.add_all(
        [
            StockItem(
                name="Ração Seca Cães Adultos (Saco 15kg)",
                category="Ração",
                quantity=12,
                unit="sacos",
                min_quantity=6,
                status=StockStatus.NORMAL.value,
            ),
            StockItem(
                name="Ração Seca Cães Filhotes (Saco 10kg)",
                category="Ração",
                quantity=2,
                unit="sacos",
                min_quantity=4,
                status=StockStatus.CRITICO.value,
            ),
            StockItem(
                name="Ração Gatos Castrados (Saco 10kg)",
                category="Ração",
                quantity=5,
                unit="sacos",
                min_quantity=3,
                status=StockStatus.NORMAL.value,
            ),
            StockItem(
                name="Areia Sanitária para Gatos (4kg)",
                category="Higiene",
                quantity=3,
                unit="pacotes",
                min_quantity=5,
                status=StockStatus.CRITICO.value,
            ),
            StockItem(
                name="Tapete Higiênico Descartável (30 un)",
                category="Higiene",
                quantity=8,
                unit="pacotes",
                min_quantity=4,
                status=StockStatus.NORMAL.value,
            ),
            StockItem(
                name="Coleiras e Guias Sortidas",
                category="Acessórios",
                quantity=14,
                unit="unidades",
                min_quantity=5,
                status=StockStatus.NORMAL.value,
            ),
        ]
    )
    db.commit()


def _seed_financial(db: Session) -> None:
    """Insert initial realistic NGO financial transactions."""
    db.add_all(
        [
            FinancialTransaction(
                tx_date=date(2026, 9, 5),
                tx_type=TransactionType.ENTRADA.value,
                category="Doação PIX",
                description="Campanha mensal de padrinhos (18 apoiadores)",
                amount_cents=145000,
                payment_method="PIX",
                status=TransactionStatus.PAGO.value,
                related_animal=None,
                created_by="coordenacao@patasepelos.org.br",
            ),
            FinancialTransaction(
                tx_date=date(2026, 9, 12),
                tx_type=TransactionType.ENTRADA.value,
                category="Rifa / Brechó",
                description="Brechó solidário na Praça 25 de Julho",
                amount_cents=82000,
                payment_method="Dinheiro",
                status=TransactionStatus.PAGO.value,
                related_animal=None,
                created_by="coordenacao@patasepelos.org.br",
            ),
            FinancialTransaction(
                tx_date=date(2026, 9, 16),
                tx_type=TransactionType.SAIDA.value,
                category="Ração",
                description="Compra de 180kg Ração Adulto Premium",
                amount_cents=96000,
                payment_method="Transferência",
                status=TransactionStatus.PAGO.value,
                related_animal=None,
                created_by="coordenacao@patasepelos.org.br",
            ),
            FinancialTransaction(
                tx_date=date(2026, 9, 20),
                tx_type=TransactionType.SAIDA.value,
                category="Clínica Veterinária",
                description=(
                    "Fatura cirurgia ortopédica e internação - Clínica Parceira"
                ),
                amount_cents=68000,
                payment_method="PIX",
                status=TransactionStatus.PENDENTE.value,
                related_animal="Pipoca",
                created_by="coordenacao@patasepelos.org.br",
            ),
        ]
    )
    db.commit()
