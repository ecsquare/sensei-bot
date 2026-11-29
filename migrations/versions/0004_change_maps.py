"""Change maps: the picture of what each PR changed (parts, connections, flows), drawn by Claude.

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("deliverables", sa.Column("map", JSONB))
    op.execute("NOTIFY pgrst, 'reload schema'")


def downgrade():
    op.drop_column("deliverables", "map")
    op.execute("NOTIFY pgrst, 'reload schema'")
