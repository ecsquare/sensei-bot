"""Table definitions: the schema Alembic migrates and the app reads through PostgREST."""
from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Column, ForeignKey, Identity, Index, Integer, MetaData, Table, Text,
    UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP

metadata = MetaData()
TS = TIMESTAMP(timezone=True)

repos = Table(
    "repos", metadata,
    Column("full_name", Text, primary_key=True),
    Column("added_at", TS, nullable=False, server_default=func.now()),
)

colleagues = Table(
    "colleagues", metadata,
    Column("login", Text, primary_key=True),
    Column("name", Text),
    Column("avatar_url", Text),
)

deliverables = Table(
    "deliverables", metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("repo", Text, ForeignKey("repos.full_name", ondelete="CASCADE"), nullable=False),
    Column("number", Integer, nullable=False),
    Column("title", Text, nullable=False),
    Column("body", Text, nullable=False, server_default=""),
    Column("url", Text, nullable=False),
    Column("author", Text, nullable=False),
    Column("owner", Text, ForeignKey("colleagues.login"), nullable=False),
    Column("agent", Text),
    Column("merged_at", TS, nullable=False),
    Column("additions", Integer, nullable=False, server_default="0"),
    Column("deletions", Integer, nullable=False, server_default="0"),
    Column("files", JSONB, nullable=False, server_default="[]"),
    Column("seen_at", TS, nullable=False, server_default=func.now()),
    UniqueConstraint("repo", "number"),
    Index("deliverables_merged_at_idx", "merged_at"),
)

ideas = Table(
    "ideas", metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("key", Text, nullable=False, unique=True),
    Column("name", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("owner", Text, ForeignKey("colleagues.login"), nullable=False),
    Column("created_at", TS, nullable=False, server_default=func.now()),
    CheckConstraint("kind in ('concept', 'decision')", name="ideas_kind_check"),
)

deliverable_ideas = Table(
    "deliverable_ideas", metadata,
    Column("deliverable_id", BigInteger, ForeignKey("deliverables.id", ondelete="CASCADE"), primary_key=True),
    Column("idea_id", BigInteger, ForeignKey("ideas.id", ondelete="CASCADE"), primary_key=True),
)

learners = Table(
    "learners", metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("name", Text, nullable=False, unique=True),
    Column("created_at", TS, nullable=False, server_default=func.now()),
)

mastery = Table(
    "mastery", metadata,
    Column("learner_id", BigInteger, ForeignKey("learners.id", ondelete="CASCADE"), primary_key=True),
    Column("idea_id", BigInteger, ForeignKey("ideas.id", ondelete="CASCADE"), primary_key=True),
    Column("mastered_at", TS, nullable=False, server_default=func.now()),
)

quiz_answers = Table(
    "quiz_answers", metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("learner_id", BigInteger, ForeignKey("learners.id", ondelete="CASCADE"), nullable=False),
    Column("idea_id", BigInteger, ForeignKey("ideas.id", ondelete="SET NULL")),
    Column("question", Text, nullable=False),
    Column("correct", Boolean, nullable=False),
    Column("points", Integer, nullable=False, server_default="0"),
    Column("answered_at", TS, nullable=False, server_default=func.now()),
    Index("quiz_answers_learner_idx", "learner_id", "answered_at"),
)

settings = Table(
    "settings", metadata,
    Column("key", Text, primary_key=True),
    Column("value", JSONB, nullable=False),
)
