"""End-to-end Alembic migration test verifying upgrade 0001 -> 0002 -> 0003 backfill."""

import sqlite3
import uuid
from pathlib import Path

from alembic import command
from alembic.config import Config

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_MIGRATION_TEST_ROOT = _PROJECT_ROOT / "test_outputs" / "migration_tests"


def test_alembic_0003_backfills_fks_converts_dates_and_drops_vacinas() -> None:
    """Verify migration 0003 safely upgrades legacy 0002 records without data loss."""
    case_dir = _MIGRATION_TEST_ROOT / f"mig_{uuid.uuid4().hex[:8]}"
    case_dir.mkdir(parents=True, exist_ok=True)
    db_path = case_dir / "legacy.db"
    db_url = f"sqlite:///{db_path}"

    alembic_cfg = Config(str(_PROJECT_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(_PROJECT_ROOT / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    # Upgrade to 0002 first
    command.upgrade(alembic_cfg, "0002_add_photos_tables")

    # Insert realistic legacy 0002 rows (string dates, 'Hoje', unaccented statuses)
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "INSERT INTO lares_temporarios "
            "(id, volunteer_name, contact, neighborhood, capacity, "
            "active_animals_csv) "
            "VALUES (1, 'Maria Silva', '55999', 'Centro', 2, 'Rex')"
        )
        conn.execute(
            "INSERT INTO animais (id, name, species, breed, size, age_approx, "
            "gender, status, intake_date, neutered, location, microchip, "
            "rescue_notes, temperament, foster_history_text) "
            "VALUES (1, 'Rex', 'Canina', 'SRD', 'Medio', '2 anos', 'Macho', "
            "'Lar Temporario', '12/08/2026', 1, 'Maria Silva (Centro)', '', "
            "'Nota', 'Docil', 'Hist')"
        )
        conn.execute(
            "INSERT INTO animais (id, name, species, breed, size, age_approx, "
            "gender, status, intake_date, neutered, location, microchip, "
            "rescue_notes, temperament, foster_history_text) "
            "VALUES (2, 'Bela', 'Felina', 'SRD', 'Pequeno', '1 ano', 'Femea', "
            "'Disponivel para Adocao', 'Hoje', 1, 'Sede', '', 'Nota', 'Calma', '')"
        )
        conn.execute(
            "INSERT INTO eventos_clinicos "
            "(id, animal_id, date, title, category, veterinarian, notes) "
            "VALUES (1, 1, '20/08/2026', 'Consulta', 'Consulta', 'Dra Ana', 'Ok')"
        )
        conn.execute(
            "INSERT INTO itens_estoque "
            "(id, name, category, quantity, unit, lot_number, expiration_date, "
            "min_quantity, status) "
            "VALUES (1, 'Racao', 'Racao', 1, 'sacos', '-', '-', 3, "
            "'Estoque Critico')"
        )
        conn.execute(
            "INSERT INTO termos_adocao "
            "(id, adopter_name, adopter_cpf, adopter_contact, adopter_address, "
            "animal_name, animal_species, adoption_date, status) "
            "VALUES (1, 'Carlos', '000', '55999', 'Rua A', 'Bela', 'Felina', "
            "'15/09/2026', 'Concluida')"
        )
        conn.execute(
            "INSERT INTO lancamentos_financeiros "
            "(id, tx_date, tx_type, category, description, amount_cents, "
            "payment_method, status, related_animal) "
            "VALUES (1, '16/09/2026', 'Saida', 'Racao', 'Compra', 10000, 'PIX', "
            "'Pago', 'Rex')"
        )
        conn.commit()

    # Upgrade to head (0003)
    command.upgrade(alembic_cfg, "head")

    with sqlite3.connect(str(db_path)) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert "vacinas" not in tables

        rex = conn.execute(
            "SELECT status, intake_date, temporary_home_id FROM animais WHERE id = 1"
        ).fetchone()
        assert rex == ("Lar Temporário", "2026-08-12", 1)

        bela = conn.execute(
            "SELECT status, intake_date FROM animais WHERE id = 2"
        ).fetchone()
        assert bela[0] == "Disponível para Adoção"
        assert len(bela[1]) == 10  # YYYY-MM-DD parsed from 'Hoje'

        ev = conn.execute(
            "SELECT event_date FROM eventos_clinicos WHERE id = 1"
        ).fetchone()
        assert ev == ("2026-08-20",)

        stock = conn.execute("SELECT status FROM itens_estoque WHERE id = 1").fetchone()
        assert stock == ("Estoque Crítico",)

        term = conn.execute(
            "SELECT animal_id, adoption_date FROM termos_adocao WHERE id = 1"
        ).fetchone()
        assert term == (2, "2026-09-15")

        tx = conn.execute(
            "SELECT tx_date, tx_type, animal_id FROM lancamentos_financeiros "
            "WHERE id = 1"
        ).fetchone()
        assert tx == ("2026-09-16", "Saída", 1)
