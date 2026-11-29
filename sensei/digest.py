"""Digests: one Claude call per merged PR, storing only what Claude distills.

Claude reads the PR's title, description, commit messages and changed file names, never the code.
It also sees the repo's known ideas, so a later PR changes an existing idea instead of duplicating it.
"""
import re
from datetime import datetime, timezone

from . import claude, store, watcher

MAX_ATTEMPTS = 3
PER_RUN = 10
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

SYSTEM = """You digest one merged pull request for Sensei, a tool that helps developers keep up with
what their teammates' coding agents ship. You see the PR's title, description, commit messages and the
names of the files it changed. You do not see the code. Work only from what is written; never invent
details the text doesn't support.

Write:
- summary: one or two plain sentences on what changed and why.
- intent: the PR's main purpose.
- ideas: the 1 to 4 concepts and decisions a teammate should understand. A concept is a domain idea
  (e.g. "Link expiry"); a decision is a choice the PR made, with its reason in `why`. Give each a short
  lowercase-hyphenated key. If an idea is in the list of known ideas, reuse its exact key and set role to
  "changed" (this PR changes it) or "used" (it relies on it unchanged); otherwise role is "introduced".
  `note` says what this PR did to the idea, in a few words. `why` is "" for concepts.
- risks: what this PR leaves fragile or unverified, as stated or clearly implied by the text.
- links: earlier PRs in the list of recent PRs that this one builds on, fixes, reverts or relates to.
  Leave empty when nothing in the text connects them.
- quiz: 2 or 3 questions that test understanding, not recall. Each tests one of your ideas (idea_key).
  Use kinds "why" (the reason for a decision), "connection" (how it relates to another PR or idea) or
  "risk" (what can go wrong) with exactly 4 options and the right one's index in `answer`; make the wrong
  options plausible. Add at most one "explain" question asking the reader to explain something in their
  own words: no options (empty list), answer -1, and 2 to 4 key_points a good answer mentions.
  For non-explain questions, key_points is an empty list. `explanation` is shown after answering."""

_s = {"type": "string"}
_list = lambda items: {"type": "array", "items": items}  # noqa: E731
_obj = lambda props: {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}  # noqa: E731
SCHEMA = _obj({
    "summary": _s,
    "intent": {"type": "string", "enum": ["feature", "fix", "refactor", "security", "performance", "docs", "test", "chore"]},
    "ideas": _list(_obj({"key": _s, "name": _s, "kind": {"type": "string", "enum": ["concept", "decision"]},
                         "explanation": _s, "why": _s, "role": {"type": "string", "enum": ["introduced", "changed", "used"]},
                         "note": _s})),
    "risks": _list(_obj({"text": _s, "severity": {"type": "string", "enum": ["low", "medium", "high"]}})),
    "links": _list(_obj({"to_number": {"type": "integer"},
                         "relation": {"type": "string", "enum": ["builds_on", "fixes", "reverts", "related"]}, "note": _s})),
    "quiz": _list(_obj({"idea_key": _s, "kind": {"type": "string", "enum": ["why", "connection", "risk", "explain"]},
                        "question": _s, "options": _list(_s), "answer": {"type": "integer"}, "explanation": _s,
                        "key_points": _list(_s)})),
})


def prompt(d, pr, commits, files, known_ideas, recent):
    """The user message for one PR. Only text: no diffs."""
    lines = [f"Repository: {d['repo']}", f"PR #{d['number']}: {pr['title']}",
             f"Author: {d['author']}" + (f", written with {d['agent']}" if d.get("agent") else ""),
             "", "Description:", (pr.get("body") or "(none)").strip(), "", "Commit messages:"]
    lines += [f"- {c['commit']['message'].strip()}" for c in commits] or ["(none)"]
    lines += ["", "Files changed:"] + ([f"- {f['filename']}" for f in files] or ["(none)"])
    lines += ["", "Known ideas in this repo (reuse these keys when the PR concerns them):"]
    lines += [f"- {i['key']} ({i['kind']}): {i['name']}" for i in known_ideas] or ["(none yet)"]
    lines += ["", "Recent PRs in this repo:"] + ([f"- #{r['number']}: {r['title']}" for r in recent] or ["(none)"])
    return "\n".join(lines)


def save(d, digest, model):
    """Store one digest. Ideas are reused by (repo, key); a changed idea retires its older questions."""
    now = datetime.now(timezone.utc).isoformat()
    existing = {i["key"]: i for i in store.select("ideas", repo=f"eq.{d['repo']}")}
    ideas = [i for i in digest["ideas"] if SLUG.match(i["key"])]
    rows = []
    for i in ideas:
        old = existing.get(i["key"])
        if old and i["role"] == "used":
            continue  # nothing about the idea itself changed
        rows.append({"repo": d["repo"], "key": i["key"], "name": i["name"], "kind": i["kind"],
                     "explanation": i["explanation"], "why": i["why"] or None,
                     "owner": old["owner"] if old else d["owner"]})  # the colleague who introduced it keeps it
    store.upsert("ideas", rows, "repo,key")
    ids = {i["key"]: i["id"] for i in store.select("ideas", select="id,key", repo=f"eq.{d['repo']}")}

    roles = [{"deliverable_id": d["id"], "idea_id": ids[i["key"]],
              "role": "changed" if i["role"] == "introduced" and i["key"] in existing else i["role"],
              "note": i["note"] or None} for i in ideas]
    store.upsert("deliverable_ideas", roles, "deliverable_id,idea_id")
    changed = [r["idea_id"] for r in roles if r["role"] == "changed"]
    if changed:  # older questions about a changed idea may no longer be true
        store.update("quiz_questions", {"retired_at": now}, idea_id=f"in.({','.join(map(str, changed))})",
                     deliverable_id=f"neq.{d['id']}", retired_at="is.null")

    numbers = {r["number"]: r["id"] for r in store.select("deliverables", select="id,number", repo=f"eq.{d['repo']}")}
    store.upsert("deliverable_links", [{"from_id": d["id"], "to_id": numbers[link["to_number"]], "relation": link["relation"],
                                        "note": link["note"] or None}
                                       for link in digest["links"] if link["to_number"] in numbers and numbers[link["to_number"]] != d["id"]],
                 "from_id,to_id")

    store.delete("quiz_questions", deliverable_id=f"eq.{d['id']}")  # a re-digest replaces its own questions
    questions = []
    for q in digest["quiz"]:
        if q["idea_key"] not in ids:
            continue
        if q["kind"] == "explain":
            if not q["key_points"]:
                continue
            options, answer, points = None, None, q["key_points"]
        else:
            if len(q["options"]) != 4 or not 0 <= q["answer"] < 4:
                continue  # malformed multiple choice: drop it rather than store a broken question
            options, answer, points = q["options"], q["answer"], None
        questions.append({"deliverable_id": d["id"], "idea_id": ids[q["idea_key"]], "kind": q["kind"], "question": q["question"],
                          "options": options, "answer": answer, "explanation": q["explanation"], "key_points": points})
    if questions:
        store.insert("quiz_questions", questions)

    store.update("deliverables", {"summary": digest["summary"], "intent": digest["intent"], "risks": digest["risks"],
                                  "digested_at": now, "digest_model": model, "digest_error": None},
                 id=f"eq.{d['id']}")


def digest_one(d):
    """Re-read one PR's text from GitHub, ask Claude, store the digest. Raises on failure."""
    repo, n = d["repo"], d["number"]
    pr = watcher.gh(f"/repos/{repo}/pulls/{n}")
    commits = watcher.gh(f"/repos/{repo}/pulls/{n}/commits?per_page=100")
    files = watcher.gh(f"/repos/{repo}/pulls/{n}/files?per_page=100")
    known = store.select("ideas", select="key,kind,name", repo=f"eq.{repo}", order="created_at")
    recent = store.select("deliverables", select="number,title", repo=f"eq.{repo}", number=f"neq.{n}",
                          order="merged_at.desc", limit="30")
    data, model = claude.structured(SYSTEM, prompt(d, pr, commits, files, known, recent), SCHEMA)
    save(d, data, model)


def digest_pending(limit=PER_RUN):
    """Digest PRs that have no digest yet, oldest first so ideas build up in the order they shipped."""
    if not claude.configured():
        return 0
    pending = store.select("deliverables", select="id,repo,number,author,owner,agent,digest_attempts",
                           digested_at="is.null", digest_attempts=f"lt.{MAX_ATTEMPTS}", order="merged_at.asc", limit=str(limit))
    for d in pending:
        try:
            digest_one(d)
        except Exception as e:  # recorded on the PR; retried next run, counting only failures that are the PR's
            temporary = isinstance(e, claude.ClaudeError) and e.temporary
            store.update("deliverables", {"digest_error": str(e)[:500],
                                          "digest_attempts": d["digest_attempts"] + (0 if temporary else 1)},
                         id=f"eq.{d['id']}")
            if temporary:
                break  # Claude is unavailable: stop this run instead of failing every PR
    return len(pending)
