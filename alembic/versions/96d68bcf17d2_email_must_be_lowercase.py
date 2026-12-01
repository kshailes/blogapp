"""email must be lowercase

Revision ID: 96d68bcf17d2
Revises: be685aa33456
Create Date: 2026-12-01 12:08:31.328201

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '96d68bcf17d2'
down_revision: Union[str, Sequence[str], None] = 'be685aa33456'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_check_constraint("email_lowercase", "users", "email = lower(email)")

def downgrade() -> None:
    op.drop_constraint("email_lowercase", "users", type_="check")
