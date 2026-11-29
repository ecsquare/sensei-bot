from sensei.store import in_list
from sensei.watcher import clean_repos, detect

CLAUDE = "Fix\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
CODEX = "Fix\n\nCo-authored-by: Codex <codex@openai.com>"

assert detect("Body\n🤖 Generated with [Claude Code](https://claude.com/claude-code)", [], "ana", None) == ("claude", "ana")
assert detect("", ["wip", CODEX], "ana", None) == ("codex", "ana")
assert detect("", [CLAUDE], "ana", None) == ("claude", "ana")
assert detect("", ["plain human commit"], "ana", "bob") == (None, "ana")
assert detect("", [], "copilot-swe-agent[bot]", "bob") == ("copilot", "bob")  # bot PR: owner is the merger
assert detect("", [], "dependabot[bot]", "bob") == (None, "dependabot[bot]")  # not a coding agent

assert clean_repos(["a/b", "https://github.com/A/B/", "c/d"]) == ["a/b", "c/d"]  # url form, case-insensitive dedupe
for bad in (["nope"], ["a/b/c"], ["a/b;rm"], "a/b", [f"o/r{i}" for i in range(21)]):
    try:
        clean_repos(bad)
        raise AssertionError(f"accepted {bad}")
    except ValueError:
        pass

assert in_list(["ecsquare/sensei-bot", 'we"ird']) == 'in.("ecsquare/sensei-bot","we\\"ird")'
print("ok")
