"""Table definitions: the schema Alembic migrates and the app reads through PostgREST."""
from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Column, ForeignKey, Identity, Index, Integer, MetaData, Table, Text,
    UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP

metadata = MetaData()
TS = TIMESTAMP(timezone=True)
INTENTS = "('feature', 'fix', 'refactor', 'security', 'performance', 'docs', 'test', 'chore')"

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
    Column("url", Text, nullable=False),
    Column("author", Text, nullable=False),
    Column("owner", Text, ForeignKey("colleagues.login"), nullable=False),
    Column("agent", Text),
    Column("merged_at", TS, nullable=False),
    Column("additions", Integer, nullable=False, server_default="0"),
    Column("deletions", Integer, nullable=False, server_default="0"),
    Column("files", JSONB, nullable=False, server_default="[]"),
    Column("seen_at", TS, nullable=False, server_default=func.now()),
    # the digest Claude writes; the PR's own text is never stored
    Column("summary", Text),
    Column("intent", Text),
    Column("risks", JSONB, nullable=False, server_default="[]"),
    Column("digested_at", TS),
    Column("digest_model", Text),
    Column("digest_error", Text),
    Column("digest_attempts", Integer, nullable=False, server_default="0"),
    Column("map", JSONB),  # the change map from the map-change skill
    UniqueConstraint("repo", "number"),
    CheckConstraint(f"intent in {INTENTS}", name="deliverables_intent_check"),
    Index("deliverables_merged_at_idx", "merged_at"),
)

ideas = Table(
    "ideas", metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("repo", Text, ForeignKey("repos.full_name", ondelete="CASCADE"), nullable=False),
    Column("key", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("owner", Text, ForeignKey("colleagues.login"), nullable=False),
    Column("created_at", TS, nullable=False, server_default=func.now()),
    Column("explanation", Text, nullable=False, server_default=""),
    Column("why", Text),
    UniqueConstraint("repo", "key", name="ideas_repo_key_key"),
    CheckConstraint("kind in ('concept', 'decision')", name="ideas_kind_check"),
)

deliverable_ideas = Table(
    "deliverable_ideas", metadata,
    Column("deliverable_id", BigInteger, ForeignKey("deliverables.id", ondelete="CASCADE"), primary_key=True),
    Column("idea_id", BigInteger, ForeignKey("ideas.id", ondelete="CASCADE"), primary_key=True),
    Column("role", Text, nullable=False, server_default="used"),
    Column("note", Text),
    CheckConstraint("role in ('introduced', 'changed', 'used')", name="deliverable_ideas_role_check"),
)

deliverable_links = Table(
    "deliverable_links", metadata,
    Column("from_id", BigInteger, ForeignKey("deliverables.id", ondelete="CASCADE"), primary_key=True),
    Column("to_id", BigInteger, ForeignKey("deliverables.id", ondelete="CASCADE"), primary_key=True),
    Column("relation", Text, nullable=False),
    Column("note", Text),
    CheckConstraint("relation in ('builds_on', 'fixes', 'reverts', 'related')", name="deliverable_links_relation_check"),
)

quiz_questions = Table(
    "quiz_questions", metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("deliverable_id", BigInteger, ForeignKey("deliverables.id", ondelete="CASCADE"), nullable=False),
    Column("idea_id", BigInteger, ForeignKey("ideas.id", ondelete="CASCADE"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("question", Text, nullable=False),
    Column("options", JSONB),
    Column("answer", Integer),
    Column("explanation", Text, nullable=False),
    Column("key_points", JSONB),
    Column("created_at", TS, nullable=False, server_default=func.now()),
    Column("retired_at", TS),
    CheckConstraint("kind in ('why', 'connection', 'risk', 'explain')", name="quiz_questions_kind_check"),
    Index("quiz_questions_idea_idx", "idea_id"),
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
    Column("correct", Boolean, nullable=False),
    Column("points", Integer, nullable=False, server_default="0"),
    Column("answered_at", TS, nullable=False, server_default=func.now()),
    Index("quiz_answers_learner_idx", "learner_id", "answered_at"),
    Column("question_id", BigInteger, ForeignKey("quiz_questions.id", ondelete="SET NULL")),
)

settings = Table(
    "settings", metadata,
    Column("key", Text, primary_key=True),
    Column("value", JSONB, nullable=False),
)
