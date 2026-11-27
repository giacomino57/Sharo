"""Adopt the existing users table without replacing legacy migrations.

Revision ID: 0001_adopt_users
Revises:
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0001_adopt_users"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    inspector = inspect(connection)
    if "users" not in inspector.get_table_names():
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("email", sa.Text(), nullable=False),
            sa.Column("hashed_password", sa.Text(), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False),
        )
        inspector = inspect(connection)

    indexes = {index["name"] for index in inspector.get_indexes("users")}
    if "ix_users_id" not in indexes:
        op.create_index("ix_users_id", "users", ["id"], unique=False)
    if "ix_users_email" not in indexes:
        op.create_index("ix_users_email", "users", ["email"], unique=True)


def downgrade() -> None:
    # This migration adopts a table that may contain pre-existing user data.
    # Keep both the table and its indexes intact on downgrade.
    pass

