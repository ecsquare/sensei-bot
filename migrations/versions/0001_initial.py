"""Initial schema: watched repos, Deliverables, ideas, learners, mastery and quiz answers.

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TS = sa.TIMESTAMP(timezone=True)
TABLES = ["repos", "colleagues", "deliverables", "ideas", "deliverable_ideas", "learners", "mastery", "quiz_answers"]


def upgrade():
    op.create_table(
        "repos",
        sa.Column("full_name", sa.Text, primary_key=True),
        sa.Column("added_at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "colleagues",
        sa.Column("login", sa.Text, primary_key=True),
        sa.Column("name", sa.Text),
        sa.Column("avatar_url", sa.Text),
    )
    op.create_table(
        "deliverables",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("repo", sa.Text, sa.ForeignKey("repos.full_name", ondelete="CASCADE"), nullable=False),
        sa.Column("number", sa.Integer, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("body", sa.Text, nullable=False, server_default=""),
        sa.Column("url", sa.Text, nullable=False),
        sa.Column("author", sa.Text, nullable=False),
        sa.Column("owner", sa.Text, sa.ForeignKey("colleagues.login"), nullable=False),
        sa.Column("agent", sa.Text),
        sa.Column("merged_at", TS, nullable=False),
        sa.Column("additions", sa.Integer, nullable=False, server_default="0"),
        sa.Column("deletions", sa.Integer, nullable=False, server_default="0"),
        sa.Column("files", JSONB, nullable=False, server_default="[]"),
        sa.Column("seen_at", TS, nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("repo", "number"),
    )
    op.create_index("deliverables_merged_at_idx", "deliverables", ["merged_at"])
    op.create_table(
        "ideas",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("key", sa.Text, nullable=False, unique=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("owner", sa.Text, sa.ForeignKey("colleagues.login"), nullable=False),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("kind in ('concept', 'decision')", name="ideas_kind_check"),
    )
    op.create_table(
        "deliverable_ideas",
        sa.Column("deliverable_id", sa.BigInteger, sa.ForeignKey("deliverables.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("idea_id", sa.BigInteger, sa.ForeignKey("ideas.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_table(
        "learners",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("name", sa.Text, nullable=False, unique=True),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "mastery",
        sa.Column("learner_id", sa.BigInteger, sa.ForeignKey("learners.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("idea_id", sa.BigInteger, sa.ForeignKey("ideas.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("mastered_at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "quiz_answers",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("learner_id", sa.BigInteger, sa.ForeignKey("learners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("idea_id", sa.BigInteger, sa.ForeignKey("ideas.id", ondelete="SET NULL")),
        sa.Column("question", sa.Text, nullable=False),
        sa.Column("correct", sa.Boolean, nullable=False),
        sa.Column("points", sa.Integer, nullable=False, server_default="0"),
        sa.Column("answered_at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("quiz_answers_learner_idx", "quiz_answers", ["learner_id", "answered_at"])

    # Supabase exposes the public schema to its anon key. RLS with no policies locks the
    # tables to the secret key the Sprites connector holds (service_role bypasses RLS).
    for t in TABLES + ["alembic_version"]:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
    op.bulk_insert(sa.table("repos", sa.column("full_name", sa.Text)), [{"full_name": "ecsquare/sensei-demo-factory"}])
    op.execute("NOTIFY pgrst, 'reload schema'")  # PostgREST picks up the new tables now


def downgrade():
    for t in reversed(TABLES):
        op.drop_table(t)
    op.execute("NOTIFY pgrst, 'reload schema'")
