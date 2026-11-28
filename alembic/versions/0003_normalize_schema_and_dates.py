"""Normalize relational foreign keys, native Date columns, and drop legacy vacinas.

Revision ID: 0003_normalize_schema_and_dates
Revises: 0002_add_photos_tables
Create Date: 2026-11-28
"""

from collections.abc import Sequence
from datetime import date, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0003_normalize_schema_and_dates"
down_revision: str | Sequence[str] | None = "0002_add_photos_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _parse_legacy_date(raw: str | None) -> date:
    """Parse DD/MM/YYYY or YYYY-MM-DD legacy text dates into a native date."""
    text = (raw or "").strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return date.today()


def _migrate_string_date_column(
    conn: sa.Connection,
    table_name: str,
    old_col: str,
    new_col: str,
) -> None:
    """Safely migrate a legacy String date column to native Date on SQLite & PG."""
    temp_col = f"{new_col}_tmp_dt"
    op.add_column(table_name, sa.Column(temp_col, sa.Date(), nullable=True))

    rows = conn.execute(sa.text(f"SELECT id, {old_col} FROM {table_name}")).fetchall()
    for row_id, raw_val in rows:
        parsed = _parse_legacy_date(str(raw_val) if raw_val is not None else "")
        conn.execute(
            sa.text(f"UPDATE {table_name} SET {temp_col} = :dt WHERE id = :row_id"),
            {"dt": parsed, "row_id": row_id},
        )

    with op.batch_alter_table(table_name) as batch_op:
        batch_op.drop_column(old_col)
        batch_op.alter_column(
            temp_col,
            new_column_name=new_col,
            existing_type=sa.Date(),
            nullable=False,
        )


def upgrade() -> None:
    """Normalize schema: drop vacinas, add FKs, convert dates, normalize statuses."""
    conn = op.get_bind()

    # 1. Remove unused vacinas table and dead active_animals_csv column
    op.drop_table("vacinas")
    with op.batch_alter_table("lares_temporarios") as batch_op:
        batch_op.drop_column("active_animals_csv")

    # 2. Add normalized foreign key columns
    with op.batch_alter_table("animais") as batch_op:
        batch_op.add_column(sa.Column("temporary_home_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_animais_temporary_home_id",
            "lares_temporarios",
            ["temporary_home_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_animais_temporary_home_id", ["temporary_home_id"])

    with op.batch_alter_table("termos_adocao") as batch_op:
        batch_op.add_column(sa.Column("animal_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_termos_adocao_animal_id",
            "animais",
            ["animal_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_termos_adocao_animal_id", ["animal_id"])

    with op.batch_alter_table("lancamentos_financeiros") as batch_op:
        batch_op.add_column(sa.Column("animal_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_lancamentos_animal_id",
            "animais",
            ["animal_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_lancamentos_animal_id", ["animal_id"])

    # 3. Backfill foreign keys from legacy string fields
    homes = conn.execute(
        sa.text("SELECT id, volunteer_name FROM lares_temporarios")
    ).fetchall()
    animals = conn.execute(
        sa.text("SELECT id, name, location, status FROM animais")
    ).fetchall()
    for animal_id, _name, location, status in animals:
        if status == "Adotado":
            continue
        loc_lower = (location or "").lower()
        for home_id, volunteer_name in homes:
            if volunteer_name and volunteer_name.lower() in loc_lower:
                conn.execute(
                    sa.text(
                        "UPDATE animais SET temporary_home_id = :hid WHERE id = :aid"
                    ),
                    {"hid": home_id, "aid": animal_id},
                )
                break

    animal_by_name = {name.lower(): aid for aid, name, _, _ in animals if name}
    for term_id, animal_name in conn.execute(
        sa.text("SELECT id, animal_name FROM termos_adocao")
    ).fetchall():
        matched_id = animal_by_name.get((animal_name or "").lower())
        if matched_id is not None:
            conn.execute(
                sa.text("UPDATE termos_adocao SET animal_id = :aid WHERE id = :tid"),
                {"aid": matched_id, "tid": term_id},
            )

    for tx_id, related_animal in conn.execute(
        sa.text("SELECT id, related_animal FROM lancamentos_financeiros")
    ).fetchall():
        if related_animal:
            matched_id = animal_by_name.get(related_animal.lower())
            if matched_id is not None:
                conn.execute(
                    sa.text(
                        "UPDATE lancamentos_financeiros "
                        "SET animal_id = :aid WHERE id = :txid"
                    ),
                    {"aid": matched_id, "txid": tx_id},
                )

    # 4. Convert legacy String date columns to native Date
    _migrate_string_date_column(conn, "animais", "intake_date", "intake_date")
    _migrate_string_date_column(conn, "eventos_clinicos", "date", "event_date")
    _migrate_string_date_column(conn, "termos_adocao", "adoption_date", "adoption_date")
    _migrate_string_date_column(conn, "lancamentos_financeiros", "tx_date", "tx_date")
    op.create_index(
        "ix_lancamentos_financeiros_tx_date", "lancamentos_financeiros", ["tx_date"]
    )

    # 5. Normalize legacy unaccented status/type values to canonical PT-BR
    conn.execute(
        sa.text(
            "UPDATE animais SET status = 'Disponível para Adoção' "
            "WHERE status = 'Disponivel para Adocao'"
        )
    )
    conn.execute(
        sa.text(
            "UPDATE animais SET status = 'Lar Temporário' "
            "WHERE status = 'Lar Temporario'"
        )
    )
    conn.execute(
        sa.text(
            "UPDATE itens_estoque SET status = 'Estoque Crítico' "
            "WHERE status = 'Estoque Critico'"
        )
    )
    conn.execute(
        sa.text(
            "UPDATE lancamentos_financeiros SET tx_type = 'Saída' "
            "WHERE tx_type = 'Saida'"
        )
    )


def downgrade() -> None:
    """Revert normalized schema back to revision 0002."""
    op.drop_index(
        "ix_lancamentos_financeiros_tx_date", table_name="lancamentos_financeiros"
    )
    with op.batch_alter_table("lancamentos_financeiros") as batch_op:
        batch_op.drop_index("ix_lancamentos_animal_id")
        batch_op.drop_constraint("fk_lancamentos_animal_id", type_="foreignkey")
        batch_op.drop_column("animal_id")
        batch_op.alter_column("tx_date", type_=sa.String(length=20))

    with op.batch_alter_table("termos_adocao") as batch_op:
        batch_op.drop_index("ix_termos_adocao_animal_id")
        batch_op.drop_constraint("fk_termos_adocao_animal_id", type_="foreignkey")
        batch_op.drop_column("animal_id")
        batch_op.alter_column("adoption_date", type_=sa.String(length=20))

    with op.batch_alter_table("eventos_clinicos") as batch_op:
        batch_op.alter_column(
            "event_date",
            new_column_name="date",
            existing_type=sa.Date(),
            type_=sa.String(length=20),
        )

    with op.batch_alter_table("animais") as batch_op:
        batch_op.drop_index("ix_animais_temporary_home_id")
        batch_op.drop_constraint("fk_animais_temporary_home_id", type_="foreignkey")
        batch_op.drop_column("temporary_home_id")
        batch_op.alter_column("intake_date", type_=sa.String(length=20))

    with op.batch_alter_table("lares_temporarios") as batch_op:
        batch_op.add_column(
            sa.Column(
                "active_animals_csv",
                sa.String(length=255),
                nullable=False,
                server_default="",
            )
        )

    op.create_table(
        "vacinas",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("animal_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("date_applied", sa.String(length=20), nullable=False),
        sa.Column("next_due_date", sa.String(length=20), nullable=False),
        sa.Column("lot", sa.String(length=60), nullable=False),
        sa.Column("record_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["animal_id"], ["animais.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
