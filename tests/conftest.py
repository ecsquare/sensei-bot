"""In-memory stand-ins for Supabase (PostgREST) and GitHub, so tests run offline."""
from collections import defaultdict

import pytest

from sensei import store, watcher


class FakeStore:
    """Just enough PostgREST: eq/in/gte filters, order, upsert on a conflict key, one embed, repo cascade."""

    def __init__(self):
        self.tables = defaultdict(list)
        self.next_id = defaultdict(lambda: 1)
        self.fail = False

    @staticmethod
    def _match(row, filters):
        for k, v in filters.items():
            if k in ("select", "order", "limit", "on_conflict"):
                continue
            op, _, arg = v.partition(".")
            val = row.get(k)
            text = str(val).lower() if isinstance(val, bool) else str(val)  # PostgREST writes booleans as true/false
            if op == "eq" and text != arg:
                return False
            if op == "neq" and str(val) == arg:
                return False
            if op == "in" and str(val) not in [x.strip('"') for x in arg.strip("()").split(",")]:
                return False
            if op == "gte" and not str(val) >= arg:
                return False
            if op == "lt" and not float(val) < float(arg):
                return False
            if op == "is" and arg == "null" and val is not None:
                return False
            if op == "not" and arg == "is.null" and val is None:
                return False
        return True

    def select(self, table, **params):
        if self.fail:
            raise store.StoreError("database down")
        rows = [dict(r) for r in self.tables[table] if self._match(r, params)]
        if "deliverable_ideas(" in params.get("select", ""):
            for r in rows:
                r["deliverable_ideas"] = [{"idea_id": x["idea_id"], "role": x.get("role", "used")}
                                          for x in self.tables["deliverable_ideas"] if x["deliverable_id"] == r["id"]]
        if "order" in params:
            col, _, direction = params["order"].partition(".")
            rows.sort(key=lambda r: str(r.get(col) or ""), reverse=direction == "desc")
        if "limit" in params:
            rows = rows[:int(params["limit"])]
        return rows

    def upsert(self, table, rows, on_conflict):
        keys = on_conflict.split(",")
        for row in rows:
            existing = next((r for r in self.tables[table] if all(r.get(k) == row.get(k) for k in keys)), None)
            if existing:
                existing.update(row)
            else:
                if table == "repos":
                    row = {"added_at": f"{len(self.tables[table]) + 1:06}", **row}  # server_default now()
                if table in ("deliverables", "learners", "ideas", "quiz_questions"):
                    row = {"id": self.next_id[table], **row}
                    self.next_id[table] += 1
                self.tables[table].append(dict(row))

    def delete(self, table, **filters):
        gone = [r for r in self.tables[table] if self._match(r, filters)]
        self.tables[table] = [r for r in self.tables[table] if r not in gone]
        if table == "repos":  # ON DELETE CASCADE
            names = {r["full_name"] for r in gone}
            self.tables["deliverables"] = [d for d in self.tables["deliverables"] if d["repo"] not in names]

    def insert(self, table, rows):
        for row in rows:
            self.tables[table].append({"id": self.next_id[table], **row})
            self.next_id[table] += 1

    def update(self, table, values, **filters):
        for r in self.tables[table]:
            if self._match(r, filters):
                r.update(values)

    def request(self, method, table, params=None, body=None, prefer=None):
        assert method == "POST"
        self.upsert(table, body, params["on_conflict"])
        key = params["on_conflict"]
        return [next(r for r in self.tables[table] if r[key] == body[0][key])]


@pytest.fixture(autouse=True)
def no_real_claude(monkeypatch):
    """Tests never spend tokens: no credential, and any unpatched Claude call fails loudly."""
    from sensei import claude
    monkeypatch.delenv("ANTHROPIC_TOKEN", raising=False)

    def refuse(*a, **k):
        raise AssertionError("a test tried to call Claude for real")
    monkeypatch.setattr(claude, "structured", refuse)


@pytest.fixture
def db(monkeypatch):
    fake = FakeStore()
    for name in ("select", "upsert", "delete", "request", "insert", "update"):
        monkeypatch.setattr(store, name, getattr(fake, name))
    fake.tables["settings"] = [{"key": "sync_every_minutes", "value": 60}]
    return fake


@pytest.fixture
def github(monkeypatch):
    """Map of API path -> JSON response; unknown paths fail like a 404."""
    responses = {}

    def gh(path):
        if path not in responses:
            raise RuntimeError(f"404 {path}")
        return responses[path]

    monkeypatch.setattr(watcher, "gh", gh)
    monkeypatch.setattr(watcher, "_available", {"at": 0.0, "repos": []})
    return responses


def merged_pr(repo, n, *, author="ana", body="", merged_by="ana", merged_at="2026-11-28T10:00:00Z", message="Fix"):
    """Register one merged PR's GitHub responses; returns the list item for /pulls."""
    return {
        "list": {"number": n, "merged_at": merged_at, "title": f"PR {n}", "body": body,
                 "html_url": f"https://github.com/{repo}/pull/{n}", "user": {"login": author}},
        f"/repos/{repo}/pulls/{n}/commits?per_page=100": [{"commit": {"message": message}}],
        f"/repos/{repo}/pulls/{n}/files?per_page=100": [{"filename": "app.py"}],
        f"/repos/{repo}/pulls/{n}": {"merged_by": {"login": merged_by}, "additions": 5, "deletions": 1},
    }
