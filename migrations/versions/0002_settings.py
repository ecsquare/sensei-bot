"""Settings: how often Sensei fetches new merges, and when it last did.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "settings",
        sa.Column("key", sa.Text, primary_key=True),
        sa.Column("value", JSONB, nullable=False),
    )
    op.execute("ALTER TABLE settings ENABLE ROW LEVEL SECURITY")
    op.bulk_insert(sa.table("settings", sa.column("key", sa.Text), sa.column("value", JSONB)),
                   [{"key": "sync_every_minutes", "value": 60}])
    op.execute("NOTIFY pgrst, 'reload schema'")


def downgrade():
    op.drop_table("settings")
    op.execute("NOTIFY pgrst, 'reload schema'")
