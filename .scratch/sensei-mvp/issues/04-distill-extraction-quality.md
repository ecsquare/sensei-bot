# Distill extraction quality

Type: prototype
Status: open
Blocked by: 01
Parent: ../map.md

## Question

Does one LLM call per Deliverable (title, body, commit messages, file list, diff truncated to ~2k chars) produce a usable change graph? Prototype the extraction prompt and JSON schema (summary, intent, components, concepts, decisions, risks, agent, owner, **plus 2 Quiz items**) on ~5 real Deliverables from the chosen demo repos. Check that Concepts dedupe across Deliverables well enough to form connections, and that Quiz items test why/connection/risk, not trivia. Output: the prompt, the schema and a sample graph JSON, linked as assets.
