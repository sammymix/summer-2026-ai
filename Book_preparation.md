# Book preparation

Working title: **The Infrastructure Mindset — Building Real AI Products with Claude, Agents, and AWS**
(placeholder — revisit once the portfolio has real user traction to reference)

## What this book is

A theory-and-practice handbook built from this repo, written so that "another you" — someone starting from zero — could read it, understand *why* each concept exists, and rebuild every project alongside the text. Every chapter pairs a concept (theory) with a real, working project from this repo (practice) and a field-notes section pulled from actual mistakes made while building it (the "Known mistakes" entries in `CLAUDE.md` are the raw material — they are the most valuable, least fake part of this book, because they're real bugs a beginner will also hit).

Three audiences at once, in priority order:
1. **You in a year** — so the reasoning behind every decision is still legible after the tools and your own memory have moved on.
2. **A hiring manager or customer** — proof of real, shipped engineering judgment, not tutorial completion. This is also the source material for the portfolio capstone (Week 13).
3. **A stranger starting from scratch** — the actual "public book" reader, if pursued.

## Structure

Mirrors the 13-week plan's own three-month arc — don't invent a new structure, the plan already is one.

### Front matter
- Why this book exists / who it's for / how to use it (run the code, don't just read it)
- How to set up the environment (Python, venv, API key, Claude Code, Git — from Week 1 Day 1-2)
- A note on cost: this book was built on a real API budget; costs are shown, not hand-waved

### Part I — Claude & Claude Code Mastery (Weeks 1-4)

Ordered by how a reader needs to learn it, not by the week it was taught — the capstone is the payoff at the end, not the opening, since it draws on every chapter before it.

1. **The Claude Landscape** — the tool spectrum (Copilot → Cursor → Claude Code → API), how Claude works (tokens, context, models, the messages array), statelessness given real weight (not a sentence), the API-vs-claude.ai distinction. Practice preview only — no build yet.
2. **CLAUDE.md: The Instruction Layer** — moved up from last, because it's the mental model that makes every later chapter land better. The instruction budget, `@file` references, subdirectory scoping, "correction log not documentation." Show this repo's own `CLAUDE.md` evolving across four weeks as the worked example. Field notes: the Known Mistakes section itself, with 2-3 real entries traced from bug to fix.
3. **Talking to Claude: Prompt Engineering** — chain-of-thought, few-shot, role prompting, XML structure, reliable JSON output. Writing craft only, no tools yet.
4. **Tools: Giving Claude the Ability to Act** — the full tool-use loop, parallel calls, custom tools, and the safety angle: the `eval()`-avoidance lesson (real — `week3-tools/`'s AST-walking `calculate()`), tool errors as strings not exceptions.
5. **Production: Streaming, Caching, and Cost** — SSE mechanics, prompt caching's real cost impact (grounded in `modules/pricing.py`'s actual rates, not an invented scenario), Batches API, vision/PDF inputs, counting tokens before you spend them.
6. **The Infrastructure Layer: Hooks, Subagents, and MCP** — rebalanced so hooks and subagents (the two-Claude review pattern, run 6 times across these four weeks per `week3-tools/notes/week3.md`; the `eval`/`exec`/`compile`-blocking hook and its "hooks load at startup only" gotcha — both real, in `.claude/hooks/` and `CLAUDE.md`) get the depth; MCP gets real but lighter treatment since server configs are the most likely thing to go stale.
7. **The Capstone: Building a Document Q&A System** — the Week 4 build, now followable because every concept it uses was taught first. Placeholders for actual Claude Code prompts verbatim (not paraphrased) at each build step, paired with what came out and what got corrected before accepting.

Open question before drafting: five specific claims from an earlier review (a claude.ai-vs-API analogy, a `max_tokens` truncation bug, two cost-at-scale calculations, a "git init" moment) don't appear anywhere in this repo's code or notes — need confirmation these actually happened before they go in as lived experience, or they get dropped/replaced with verified material.

### Part II — Agentic AI (Weeks 5-9)
5. **What makes a system agentic** — think/act/observe, ReAct. Practice: refactoring `week3-tools/research_assistant.py` into `week5-agents/react_agent.py` — the through-line from Part I is itself a teaching moment (you already built a ReAct agent before knowing the name).
6. **Memory** — four memory types, why in-context isn't enough. Practice: `week6-memory/`. Field notes: Chroma's distance-vs-similarity trap, boolean metadata gotcha.
7. **RAG** — chunking, retrieval, agentic RAG. Practice: `week7-rag/`. Field notes: BM25 rebuild-on-ingest, deterministic chunk IDs, citation-or-it-didn't-happen.
8. **Orchestration** — multi-agent patterns, LangGraph/CrewAI. Practice: `week8-orchestration/` (in progress — write this chapter last, once the code exists).
9. **Evaluation, safety, and shipping an agentic product** — cost control, prompt injection, the July capstone.

### Part III — Shipping to Production (Weeks 10-13)
10. **Knowing if it works** — evals, observability, cost-per-run.
11. **Talking to users before scaling infrastructure** — GTM basics, the Mom Test, why this chapter sits between agents and AWS on purpose.
12. **Shipping to AWS** — IAM, EC2, S3, the manual-deploy-first philosophy.
13. **CI/CD** — Docker, ECS Fargate, GitHub Actions, zero-manual-steps pipelines.
14. **Portfolio and next chapter** — turning three capstones into a public presence.

### Appendices
- A. Full `CLAUDE.md` known-mistakes log, organized by topic (SDK, streaming, tools, hooks, MCP, testing) — this doubles as a standalone "field guide" appendix
- B. Stack reference (`docs/stack.md`) and conventions (`docs/conventions.md`), lightly narrated
- C. Project registry (`docs/PROJECT_REGISTRY.md`) as a one-page map of everything built

## Writing workflow (use Cowork for this specific job)

- Draft one chapter right after finishing the corresponding week, while the reasoning is fresh — don't wait until Week 13 to write Chapter 1
- Source of truth per chapter: that week's README (already written, in each project folder), that week's `week{N}-notes.md`, and the relevant slice of `CLAUDE.md`'s known mistakes — cite/quote real code, don't reconstruct from memory
- Once Sam has a saved writing-voice profile, draft chapters in that voice rather than generic technical-book prose
- Keep an even split: don't let "theory" sections balloon into a generic ML/AWS textbook — the whole value proposition is that every concept is anchored to code that actually runs in this repo

## Status

Part I table of contents locked at 7 chapters (see above) — reordered from an earlier capstone-first draft after review: CLAUDE.md moved up to Chapter 2, prompt engineering and tool use split into two chapters, capstone moved to the end as the payoff chapter.

Source material fully resolved. Two source transcripts in `book/sources/`: `week1-4-retrospective.md` and the complete `week1-4-full-transcript.md` (6,988 lines — 27 of 28 days across Weeks 1-4 have real session content, 25 with verbatim Claude Code prompts ready to drop into Chapter 2/7 placeholders). Chef-in-the-kitchen analogy confirmed not real anywhere — replaced with the real four-way claude.ai/API/Claude Code/Cowork distinction from Week 1 Day 1. `max_tokens` truncation bug, the 42→620 token accumulation figure, and "output costs 5x input" are all real and now used in Chapter 1. Two known-thin spots: Week 1 Day 4 (the CLAUDE.md-structure session was never captured — not a blocker, the repo's real `CLAUDE.md` is better source material anyway) and Week 4 Days 3-6 (present but thinner than Weeks 1-3's capstone days — the retrospective doc fills gaps for Chapter 7).

**Chapter 1 — The Claude Landscape: drafted.** Rewritten using real Week 1 Day 1-3 material: the four-way claude.ai/API/Claude Code/Cowork distinction, the Copilot→Cursor→Claude Code→API spectrum (real analogy table — spellcheck/find-replace/junior-dev/raw-engine), statelessness grounded in the real 42→620 token example, the models table, and a one-paragraph preview of each later chapter. The old chatbot-walkthrough content and deep CLAUDE.md material were removed — they now belong to Chapters 7 and 2 respectively.

Next: Chapter 2 — CLAUDE.md: The Instruction Layer, using Week 1 Day 3's real `/init` → trim-to-80-lines walkthrough plus this repo's own `CLAUDE.md` evolving across four weeks as the worked example.
