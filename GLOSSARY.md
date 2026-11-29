# Sensei

Sensei helps a developer keep up with what their teammates' coding agents ship, by distilling shipped work into a change graph they can explore, question, and be quizzed on.

## People and output

**Colleague**:
A human developer on the team who drives one or more coding agents.
_Avoid_: user, teammate (when meaning the owner of a Factory)

**Learner**:
The developer using Sensei to understand other Colleagues' Factories.
_Avoid_: player, user

**Agent**:
The AI coding tool that authored a Deliverable (e.g. Claude, Codex, Copilot).
_Avoid_: bot, assistant

**Factory**:
One Colleague's Agents together with everything they ship, across any number of repos. There is exactly one Factory per Colleague.
_Avoid_: pipeline, agent factory (when meaning a single repo)

**Deliverable**:
One unit a Factory ships: a merged pull request, or a direct commit when no pull request exists.
_Avoid_: change, PR (when meaning the general concept)

## Knowledge

**Change graph**:
The organized knowledge distilled from Deliverables: who shipped what, with which Agent, touching which Components, introducing which Concepts and Decisions.
_Avoid_: code graph, knowledge base

**Component**:
A part of a repo a Deliverable touches, identified by its path.
_Avoid_: module, file (when meaning the general concept)

**Concept**:
A domain idea a Deliverable introduces or changes (e.g. "retry policy").
_Avoid_: topic, tag

**Decision**:
A choice a Deliverable made and why (e.g. "cap retries at 5").
_Avoid_: rationale

**Risk**:
Something a Deliverable left unverified or fragile.

**Digest**:
The knowledge Sensei distills from one Deliverable: its summary, intent, Ideas, Risks, links to earlier Deliverables and Quiz questions. Only the Digest is kept, never the raw pull request text.
_Avoid_: distillation, analysis, extraction

**Briefing**:
What Sensei tells a Learner about the Deliverables that landed over a time window.
_Avoid_: digest, report, newsletter

**Idea**:
A Concept or a Decision. Ideas are what a Learner masters, and a later Deliverable can change an existing Idea.
_Avoid_: node, knowledge item

## Learning

**Quiz**:
A short set of questions, scoped to one Factory, that tests why, how-it-connects, and risk understanding of its Deliverables.
_Avoid_: test, exam

**Explain-back**:
The single free-text Quiz question in which the Learner explains a Deliverable in their own words.

**Mastery**:
The share of a Factory's Concepts and Decisions a Learner has answered correctly; a node's mastery is lost when a newer Deliverable changes it.
_Avoid_: score, XP
