"""Digests: keep what Claude distills from each PR, drop the PR's own text.

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TS = sa.TIMESTAMP(timezone=True)
INTENTS = "('feature', 'fix', 'refactor', 'security', 'performance', 'docs', 'test', 'chore')"


def upgrade():
    # deliverables: the digest replaces the raw body
    op.drop_column("deliverables", "body")
    op.add_column("deliverables", sa.Column("summary", sa.Text))
    op.add_column("deliverables", sa.Column("intent", sa.Text))
    op.add_column("deliverables", sa.Column("risks", JSONB, nullable=False, server_default="[]"))
    op.add_column("deliverables", sa.Column("digested_at", TS))
    op.add_column("deliverables", sa.Column("digest_model", sa.Text))
    op.add_column("deliverables", sa.Column("digest_error", sa.Text))
    op.add_column("deliverables", sa.Column("digest_attempts", sa.Integer, nullable=False, server_default="0"))
    op.create_check_constraint("deliverables_intent_check", "deliverables", f"intent in {INTENTS}")

    # ideas: scoped to a repo, with an explanation (and a reason for decisions)
    op.add_column("ideas", sa.Column("repo", sa.Text, sa.ForeignKey("repos.full_name", ondelete="CASCADE"), nullable=False))
    op.drop_constraint("ideas_key_key", "ideas", type_="unique")
    op.create_unique_constraint("ideas_repo_key_key", "ideas", ["repo", "key"])
    op.add_column("ideas", sa.Column("explanation", sa.Text, nullable=False, server_default=""))
    op.add_column("ideas", sa.Column("why", sa.Text))

    # what each PR did to each idea
    op.add_column("deliverable_ideas", sa.Column("role", sa.Text, nullable=False, server_default="used"))
    op.add_column("deliverable_ideas", sa.Column("note", sa.Text))
    op.create_check_constraint("deliverable_ideas_role_check", "deliverable_ideas", "role in ('introduced', 'changed', 'used')")

    op.create_table(
        "deliverable_links",
        sa.Column("from_id", sa.BigInteger, sa.ForeignKey("deliverables.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("to_id", sa.BigInteger, sa.ForeignKey("deliverables.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("relation", sa.Text, nullable=False),
        sa.Column("note", sa.Text),
        sa.CheckConstraint("relation in ('builds_on', 'fixes', 'reverts', 'related')", name="deliverable_links_relation_check"),
    )
    op.create_table(
        "quiz_questions",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("deliverable_id", sa.BigInteger, sa.ForeignKey("deliverables.id", ondelete="CASCADE"), nullable=False),
        sa.Column("idea_id", sa.BigInteger, sa.ForeignKey("ideas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("question", sa.Text, nullable=False),
        sa.Column("options", JSONB),
        sa.Column("answer", sa.Integer),
        sa.Column("explanation", sa.Text, nullable=False),
        sa.Column("key_points", JSONB),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
        sa.Column("retired_at", TS),
        sa.CheckConstraint("kind in ('why', 'connection', 'risk', 'explain')", name="quiz_questions_kind_check"),
    )
    op.create_index("quiz_questions_idea_idx", "quiz_questions", ["idea_id"])

    # answers point at the question they answered
    op.drop_column("quiz_answers", "question")
    op.add_column("quiz_answers", sa.Column("question_id", sa.BigInteger, sa.ForeignKey("quiz_questions.id", ondelete="SET NULL")))

    for t in ("deliverable_links", "quiz_questions"):
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
    op.execute("NOTIFY pgrst, 'reload schema'")


def downgrade():
    op.drop_column("quiz_answers", "question_id")
    op.add_column("quiz_answers", sa.Column("question", sa.Text, nullable=False, server_default=""))
    op.drop_index("quiz_questions_idea_idx", "quiz_questions")
    op.drop_table("quiz_questions")
    op.drop_table("deliverable_links")
    op.drop_constraint("deliverable_ideas_role_check", "deliverable_ideas", type_="check")
    op.drop_column("deliverable_ideas", "note")
    op.drop_column("deliverable_ideas", "role")
    op.drop_column("ideas", "why")
    op.drop_column("ideas", "explanation")
    op.drop_constraint("ideas_repo_key_key", "ideas", type_="unique")
    op.create_unique_constraint("ideas_key_key", "ideas", ["key"])
    op.drop_column("ideas", "repo")
    op.drop_constraint("deliverables_intent_check", "deliverables", type_="check")
    for c in ("digest_attempts", "digest_error", "digest_model", "digested_at", "risks", "intent", "summary"):
        op.drop_column("deliverables", c)
    op.add_column("deliverables", sa.Column("body", sa.Text, nullable=False, server_default=""))
    op.execute("NOTIFY pgrst, 'reload schema'")
