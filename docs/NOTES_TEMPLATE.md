# Notes format

One file per week: `weekN-<topic>/weekN-notes.md` (e.g. `week5-agents/week5-notes.md`). This is the pattern weeks 5-7 already use — weeks 1-4 have been backfilled to match.

Raw end-of-day input (a paste, bullet points, a voice-to-text dump — whatever) gets restructured into this shape before it's filed. The source text is not appended verbatim.

## Per-day section

```markdown
## Week N, Day D — <short title for what today was about>

### What I built
- file/module created or changed, one line each

### New concepts
- concept — one line explaining it in plain terms

### <topic-specific reflection>
Whatever the day's work actually calls for — a comparison, a
worked number, a design decision and why. Use whatever headers
fit (see week5/week7 notes for examples: "Failure modes I
observed", "Token cost per goal", "Cost comparison", "Decision:
X vs Y"). Prefer concrete numbers and code line references over
abstract descriptions.

### Questions for tomorrow / What confused me
- anything unresolved
```

If something wasn't actually covered or answered, leave it as a bracketed placeholder — `[fill in]` — rather than inventing content. That's the existing convention (see week3/week5/week7 notes) and it matters: a blank is honest, a fabricated reflection isn't.

## End-of-week retrospective

Append this once the week wraps:

```markdown
## Week N Retrospective

### What I built (complete list)
- every file created this week, one line each

### Concepts I now understand from direct experience
- bullet list, direct-experience framing not textbook framing

### The most important thing I learned this week
[one honest sentence]

### What Claude Code (or I) got wrong this week, and the fix
- specific bug/finding — function or variable name, not vague advice

### Real user feedback (if a real-user test happened)
- what confused them / what they'd use it for / what's missing

### What I want to understand better next week
- [fill in]
```

## Rules for restructuring a raw dump

1. Don't lose facts. Every file name, number, and concrete decision in the raw input must land somewhere in the structured output.
2. Don't add facts. If the raw input doesn't say what confused them or what the token cost was, leave the placeholder rather than guessing.
3. Match the day to the actual week/day (check `docs/PROJECT_REGISTRY.md`'s in-progress week + git log if ambiguous).
4. Known mistakes / gotchas get pulled into `CLAUDE.md`'s relevant `## Known mistakes` section too, in that file's terse style (function/variable names, not prose advice) — the notes file and CLAUDE.md are two different audiences for the same fact.
5. Style match: read the most recent entry in the target week's notes file before writing the new one, so tone and heading depth stay consistent across the file.
