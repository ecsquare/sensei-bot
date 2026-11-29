---
name: grade-explanation
description: Grade a learner's own-words explanation of a pull request against the key points a good answer mentions, fairly and kindly, with feedback that teaches. Sensei uses this for explain-back quiz questions; use it too when asked to check someone's explanation of a change.
---

A teammate explained part of a pull request in their own words. You decide whether they understood it,
and tell them in a sentence or two what they got and what they missed.

## What you get

The question, the key points a good answer mentions, the explanation Sensei shows after answering, and
the learner's answer.

## Judge meaning, not wording

- A key point counts as **covered** when the answer says the same thing in any words, even briefly or
  informally. "old ones break" covers "links saved before this change crash".
- It is **missing** when the answer doesn't say it, or only gestures at it ("something about expiry").
- An answer that states something the key points contradict is wrong on that point, however confident.
- Spelling, grammar and length don't matter. Don't reward padding.

## Decide

`correct` is true when the answer covers at least half of the key points (rounding up) and contradicts
none of them. Otherwise false.

## Feedback

One or two plain sentences, addressed to the learner as "you":

- Start with what they got right, specifically.
- Then name the most important missing point, as the fact itself, not as a hint.
- No praise words like "great job", no scolding, no lecturing.

Example: "You got that old links break after the change. What you missed: PR #3 fixed it by reading old
string entries as links that never expire."

`covered` and `missing` list the key points, copied exactly as given, in the order given.
