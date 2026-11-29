---
name: map-change
description: Draw one merged pull request as a small change map, the parts it touches grouped by layer, labelled connections, and 1 to 3 flows played step by step, with a Before and After when behaviour changes. Sensei's digester uses this to give each digest a picture; use it too when asked to show, draw or visualise what a PR changed.
---

A map earns its place when it shows the mechanism a reader would otherwise assemble from prose: which
parts the change touches, what passes between them, and how the main path runs before and after. If a
sentence says it faster, the map stays small. Draw as the engineer who has to live with the change, not
as a decorator.

## What you draw from

The PR's title, description, commit messages and file names. Never the code. Parts come from file paths
and from what the text says each part does. When the text doesn't say how two parts connect, don't draw
the edge.

## Pick the kind

| The PR | Draw |
|---|---|
| changes how something behaves | **Before and After**: the same flows, played on the old and the new path |
| adds something new | **After only**: the new parts and how they plug into the old ones |
| refactors without changing behaviour | **After only**, and say in one flow note that behaviour is unchanged `=` |

A change that users or callers can observe (a different response, a new rule, a closed hole) deserves a
Before and After even when only one file changed: draw the path a request takes, and let the flow notes
carry the difference, e.g. `GET /1, /2, /3 → read every note ✗` before, `random id → can't guess ✓` after.
Return no parts only when nothing observable changed, such as docs or formatting.

## Parts

- One node per part the change touches or the reader must know about: a module, file group, endpoint,
  store or outside service. Aim for 3 to 8. Skip types, tests and styling files.
- Group parts by **layer**: `interface` (screens, CLI, HTTP handlers), `logic` (services, rules),
  `data` (stores, files, tables), `external` (other repos, third-party services).
- `label` is what the part is called in plain words; `paths` are the real file paths it stands for.
- `state`: `new`, `changed`, `removed` or `same`, so the reader can point at what the PR did.
- No edge between two `external` parts. Say that link in the part's `note`.

## Connections

- Every edge is labelled with what passes or happens: `reads links.json`, `POST /?ttl=`, `returns 404`.
  An unlabelled edge says "related somehow" and isn't worth drawing.
- Draw the difference. The edge the PR adds, removes or reroutes is the point of the map; mark it with
  `state` the same way as parts.

## Flows

1 to 3 flows for the main paths ("create a link with a TTL", "open an expired link"). Each step points at
a part `id` and carries a note written as a chain line:

`→` leads to, `+` and, `=` same as, `≠` differs from, `✓` right, `✗` wrong.

Example, "open an expired link":
1. `handler` — `GET /code → look up entry`
2. `store` — `entry found + expires in the past`
3. `handler` — `→ 404, same as an unknown code =`

For Before and After, use the **same flow ids and titles** in both, so the reader plays the same path
twice and compares. Steps may differ.

## The side-by-side

Also write a short text comparison, at most 4 lines per side, for readers who don't open the map:

```
BEFORE                          AFTER
GET /code → url                 GET /code → {url, expires}
expired? n/a                    expired → 404 =
```

## Keep it honest and small

- Say what the change does today, not what names suggest.
- Fewer parts and one clear flow beat a complete inventory. The reader should see the change at a
  glance and play one flow to understand it.
- If nothing observable changed (a docs or formatting PR), return no parts and say why in one line.
