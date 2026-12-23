# Style rules for the script and the caption

Read before showing the script at gate 2 and before writing `renders/share-copy.txt`. Check the text against every rule here and fix what fails. The viewer is a colleague who chose to watch, so the text states facts and does not sell them.

## Banned patterns

Each one has a short bad and good version.

They hold for every video category, with no exception (`references/categories.md`).

- **Contrast reveal.** Do not set up a claim only to knock it down.
  - Bad: "It is not a new queue, it is a new way to retry."
  - Good: "Failed uploads now retry on their own."
- **Negation list.** Do not list what a thing is not before saying what it is.
  - Bad: "No new screens, no new settings, no new steps."
  - Good: "Uploads work as before, and a failed one retries."
- **Self-narration.** Do not announce what the next sentence does.
  - Bad: "Here is why this matters."
  - Good: Say the reason itself.
- **Tidy closer.** Do not end on a summary or a moral. End on the last fact, or on what comes next.
  - Bad: "In the end, it is all about trust."
  - Good: "Next, the team adds retry limits."
- **Fake-profound kicker.** Do not end a line on a short weighty phrase that adds no fact.
  - Bad: "Simple. Reliable. Done."
  - Good: "Retries stop after three tries."
- **Self-answered question.** Do not ask a question only to answer it.
  - Bad: "So what changes? Retries."
  - Good: "Retries are now automatic."

## Hold attention

The viewer chose to watch; these rules keep them watching without selling anything. Every fact still comes from the approved digest.

- **The intro states the outcome or the stake.** One sentence, at most 20 words, from the digest. Never announce the video: "this is a", "this video", "quick tour" and "deep dive" are banned in Line 1, and `adopt_voice.py --check-script` rejects them.
  - Bad: "This is a quick tour of the new upload flow."
  - Good: "Failed uploads now retry on their own, so nobody restarts them by hand."
- **Stake.** The digest's first heading opens with `Stake: <what today's state costs someone: time, errors or waiting> <source link>`, or `Stake: [NEED: what today's state costs]` when no source says it. Line 2 says it (category A: the `question` line; B and legacy runs: the `why` line). Category C may lead with its number instead.
- **One worked example.** Next comes `Example: <name> — <source link>`: one concrete item from the sources (one upload, one suggestion, one request), and `<name>` is the two to four words every line will say for it, such as `Example: the photo — <link>`, not a description of it. The script follows that item through the mechanism and says `<name>` word for word in at least half of the lines after the intro. Category B has no `Example:` line: its everyday picture does this job. In category C the `Example:` line is optional.
- **One edge line.** Edge cases collapse into at most one line, naming the two that matter most, unless the run answers ask for depth.
- **No three lines in a row** share a label prefix (the label's text before a colon: "Edge: retries" and "Edge: limits" share "Edge"). `--check-script` rejects it; Demo lines do not count.
- **Delivery follows the line's job.** The category's `delivery` is the default for mechanism lines; the stake or question line is more urgent, an edge line slower and careful, the last line firm. When every line has the same `**Delivery:**`, `--check-script` warns.
- **Length.** The default target is 60-90 seconds: one core message. When the user asks for more than 120 seconds, gate 2 says so in one line and keeps what they asked.

## For the scenes

- **Name what you explain.** A concept (a job, a check, a flag, a component) named on the last-job frame (`remember`, `takeaway` or `plans`, per `references/categories.md`; `next` in a legacy run) gets one sentence on what it will do, or it is not named. "Next comes the slow check job" tells the viewer nothing; "Next, a slow check will run every eval on drafts" does. The claim check flags a named concept with no explanation.

## For the voice

- Spoken text is plain English at CEFR level A2, for listeners whose first language is not English: common everyday words, plain sentences, no idioms, slang or phrasal verbs with a hidden meaning. A product name or a term from the sources stays as it is, and the first time it is said, one short phrase says what it is.
- A line (one scene) has at most 30 spoken words. Long lines hurt Qwen3-TTS pacing and are hard to follow by ear.
- Read each line aloud in your head. Rewrite a line that has a tongue-twister, a run of consonants or a string of numbers.
- Spell out symbols and units the way a person says them ("about 40 percent", not "~40%").

## Discussion lines

Only in a discussion run (two voices, A and B). A topic line is one scene and holds several turns.

- 2 or 3 turns per topic line, alternating A and B, the turns together at most 30 words. A topic that needs more becomes two lines, so two scenes.
- A hosts: opens the topic, asks, sums up. B explains and gives the facts.
- Both speakers say only points from the approved digest, in the same tenses. Banter adds no claim.
- The intro is one A turn, or has no turn heading. Its 20-word limit applies to the joined text.
- Every sentence rule above applies to each turn. A question from A counts as a sentence.

## For the caption

- `share-copy.txt` stands alone: a reader who never opens the video learns what changes and what comes next.
- No emoji, no emoji bullets, no hashtags, no "Thoughts?", no call to action.
- The banned patterns above apply to it too.
