"""mark existing users verified

Revision ID: 4427f4466482
Revises: 721b2362d00d
Create Date: 2026-12-23 10:45:14.804999

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4427f4466482'
down_revision: Union[str, Sequence[str], None] = '721b2362d00d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        "UPDATE users SET email_verified_at = created_at "
        "WHERE email_verified_at IS NULL"
    )
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
