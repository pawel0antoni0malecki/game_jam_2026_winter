"""Add birth_date to User

Revision ID: b7d1e2f3a4c5
Revises: fe56fa70289e
Create Date: 2026-12-05 16:30:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b7d1e2f3a4c5'
down_revision = 'fe56fa70289e'
branch_labels = None
depends_on = None


def upgrade():
    # nullable: istniejące konta (np. administrator) nie mają daty urodzenia
    op.add_column('user', sa.Column('birth_date', sa.Date(), nullable=True))


def downgrade():
    op.drop_column('user', 'birth_date')
