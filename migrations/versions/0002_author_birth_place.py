"""Add birthplace to authors.

Revision ID: 0002_author_birth_place
Revises: 0001_adopt_users
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0002_author_birth_place"
down_revision = "0001_adopt_users"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    inspector = inspect(connection)
    if "Autori" not in inspector.get_table_names():
        raise RuntimeError("La tabella Autori deve esistere prima della migrazione.")

    columns = {column["name"] for column in inspector.get_columns("Autori")}
    if "LuogoNascita" not in columns:
        op.add_column("Autori", sa.Column("LuogoNascita", sa.Text(), nullable=True))


def downgrade() -> None:
    connection = op.get_bind()
    inspector = inspect(connection)
    if "Autori" not in inspector.get_table_names():
        return

    columns = {column["name"] for column in inspector.get_columns("Autori")}
    if "LuogoNascita" in columns:
        op.drop_column("Autori", "LuogoNascita")
