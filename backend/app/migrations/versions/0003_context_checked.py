"""Marca cuándo se buscó el contexto del vuelo, para no recorrer el disco en cada apertura.

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa
import app.core.types


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('projects', schema=None) as batch_op:
        batch_op.add_column(sa.Column('context_checked_at', app.core.types.UTCDateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('projects', schema=None) as batch_op:
        batch_op.drop_column('context_checked_at')
