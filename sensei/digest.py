"""Digests: one Claude call per merged PR, storing only what Claude distills.

Claude reads the PR's title, description, commit messages and changed file names, never the code.
It also sees the repo's known ideas, so a later PR changes an existing idea instead of duplicating it.
"""
import re
from datetime import datetime, timezone
from pathlib import Path

from . import claude, store, watcher

MAX_ATTEMPTS = 3
PER_RUN = 10
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

SKILLS = Path(__file__).parent / "skills"


def skill(name):
    """A skill's instructions (its SKILL.md without the frontmatter), used as Claude's system prompt."""
    text = (SKILLS / name / "SKILL.md").read_text()
    return text.split("---", 2)[2].strip() if text.startswith("---") else text


SYSTEM = skill("explain-change") + "\n\n# Also draw the change map (the `map` field)\n\n" + skill("map-change")

_s = {"type": "string"}
_list = lambda items: {"type": "array", "items": items}  # noqa: E731
_obj = lambda props: {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}  # noqa: E731
_state = {"type": "string", "enum": ["new", "changed", "removed", "same"]}
_step = _obj({"part": _s, "note": _s})
MAP = _obj({
    "kind": {"type": "string", "enum": ["before_after", "after_only", "none"]},
    "reason": _s,  # why there is no map, when kind is "none"
    "parts": _list(_obj({"id": _s, "label": _s, "layer": {"type": "string", "enum": ["interface", "logic", "data", "external"]},
                         "state": _state, "paths": _list(_s), "note": _s})),
    "edges": _list(_obj({"from": _s, "to": _s, "label": _s, "state": _state,
                         "when": {"type": "string", "enum": ["both", "before", "after"]}})),
    "flows": _list(_obj({"id": _s, "title": _s, "before": _list(_step), "after": _list(_step)})),
    "side_by_side": _obj({"before": _list(_s), "after": _list(_s)}),
})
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
    "map": MAP,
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

    store.delete("deliverable_ideas", deliverable_id=f"eq.{d['id']}")  # a re-digest replaces this PR's links
    store.delete("deliverable_links", from_id=f"eq.{d['id']}")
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
                                  "map": clean_map(digest["map"]),
                                  "digested_at": now, "digest_model": model, "digest_error": None},
                 id=f"eq.{d['id']}")


def clean_map(m):
    """Keep only what can be drawn: unique parts (at most 10), and edges and flow steps that point at them."""
    if m["kind"] == "none":
        return {"kind": "none", "reason": m["reason"]}
    parts, seen = [], set()
    for p in m["parts"]:
        if p["id"] and p["id"] not in seen and len(parts) < 10:
            seen.add(p["id"])
            parts.append(p)
    external = {p["id"] for p in parts if p["layer"] == "external"}
    edges = [e for e in m["edges"] if e["from"] in seen and e["to"] in seen and e["from"] != e["to"]
             and not (e["from"] in external and e["to"] in external)]  # two outside services: said in a note instead
    flows = []
    for f in m["flows"][:3]:
        before = [s for s in f["before"] if s["part"] in seen] if m["kind"] == "before_after" else []
        after = [s for s in f["after"] if s["part"] in seen]
        if after or before:
            flows.append({"id": f["id"], "title": f["title"], "before": before, "after": after})
    if not parts:
        return {"kind": "none", "reason": m["reason"] or "Nothing to draw from this change's text."}
    return {"kind": m["kind"], "parts": parts, "edges": edges, "flows": flows,
            "side_by_side": {"before": m["side_by_side"]["before"][:4], "after": m["side_by_side"]["after"][:4]}}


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
