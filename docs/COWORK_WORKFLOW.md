# Using Cowork for this repo

Division of labor: **Claude Code** is for writing/editing code in the moment (per the plan's own 11:00-16:00 blocks). **Cowork** is for everything that requires stepping back — documenting, reviewing across files, synthesizing weeks into chapters, tracking status. Don't try to make Cowork write your app code live; that's Claude Code's job. Cowork's edge is holding the whole repo in view at once.

## The four habits worth keeping

**1. Always point Cowork at the repo, never paste code in.**
The `summer-AI` folder is connected. Prompts like "explain what `week7-rag/hybrid_search.py` does" or "does `week6-memory/memory_store.py` follow the Chroma path convention in CLAUDE.md" get grounded answers because Cowork reads the actual file — pasted snippets lose that grounding and Cowork can't cross-check them against conventions.md or the rest of the repo.

**2. Let CLAUDE.md and docs/PROJECT_REGISTRY.md do the context-setting for you.**
Both are already written in a terse, specific style. Instead of re-explaining your stack every session, say "read CLAUDE.md and PROJECT_REGISTRY.md, then..." — same trick the plan already recommends for Claude Code sessions, works identically here.

**3. Use a fresh Cowork session as your "Session B" reviewer.**
The plan's two-Claude review pattern (Week 4, Day 2) works across tools too: after Claude Code implements something, open a new Cowork task with no prior context and ask it to review the diff cold, or spawn a subagent mid-session for the same effect. A reviewer with no memory of *why* you wrote something catches what you can't see anymore.

**4. Close every week with a synthesis pass, not just a code pass.**
End of each week: ask Cowork to (a) regenerate/update that week's README against the final code, (b) update docs/PROJECT_REGISTRY.md's status, (c) draft that week's book chapter while the reasoning is still fresh. Waiting until Week 13 to write Chapter 1 guarantees you'll have forgotten the "why."

## Daily capture

A scheduled task (`daily-learning-capture`, 8:00 PM daily) already prompts you each evening for a summary and files it into the right `week{N}-notes.md`, updates CLAUDE.md's known-mistakes log if you mention a gotcha, and flips PROJECT_REGISTRY.md status when a project ships. You don't need to remember to do this manually — just answer when it pings.

## Specific prompts worth reusing

- *"Read CLAUDE.md's known mistakes for Week N and check whether week{N} code still has any of them."* — turns your own retrospective notes into a regression check.
- *"Compare week{N}/README.md against the actual code and flag anything that's drifted."* — docs rot; this catches it before the book chapter inherits the drift.
- *"Draft Chapter {N} of Book_preparation.md's outline using week{N}'s README, notes, and CLAUDE.md gotchas as source material."* — keeps the book grounded in what actually shipped, not a generic retelling.
- *"Given this week's build-in-public notes, draft a LinkedIn/X post."* — matches the plan's Week 10+ GTM habit; worth its own weekly scheduled task once you're past Week 9.

## Things to set up next (not done yet)

- Connect the engineering plugin's connectors (GitHub especially) so Cowork can read commit history and PR diffs directly instead of just the working tree — useful once you want "what changed this week" summaries instead of manual recaps.
- Once a writing-voice profile is saved, book chapters and LinkedIn/X posts can be drafted in your actual voice instead of generic technical prose — worth doing before Part I gets drafted for real.
