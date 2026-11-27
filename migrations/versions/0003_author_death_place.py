"""Add death place to authors.

Revision ID: 0003_author_death_place
Revises: 0002_author_birth_place
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0003_author_death_place"
down_revision = "0002_author_birth_place"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    inspector = inspect(connection)
    if "Autori" not in inspector.get_table_names():
        raise RuntimeError("La tabella Autori deve esistere prima della migrazione.")

    columns = {column["name"] for column in inspector.get_columns("Autori")}
    if "LuogoMorte" not in columns:
        op.add_column("Autori", sa.Column("LuogoMorte", sa.Text(), nullable=True))


def downgrade() -> None:
    connection = op.get_bind()
    inspector = inspect(connection)
    if "Autori" not in inspector.get_table_names():
        return

    columns = {column["name"] for column in inspector.get_columns("Autori")}
    if "LuogoMorte" in columns:
        op.drop_column("Autori", "LuogoMorte")
