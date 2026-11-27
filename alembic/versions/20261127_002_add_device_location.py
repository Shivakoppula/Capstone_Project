from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "netpulse002"
down_revision: Union[str, None] = "netpulse001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("location", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("devices", "location")
