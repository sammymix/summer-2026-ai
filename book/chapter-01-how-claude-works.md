# Chapter 1 — The Claude Landscape

*Part I: Claude Code Mastery — Weeks 1-4*

Before any of this starts making sense as code, it needs to make sense as a map. "Working with Claude" isn't one activity — it's at least four different tools wearing the same name, and conflating them is where most early confusion comes from. This chapter draws that map, at the altitude you need before touching anything else in Part I: what Claude actually is underneath the interface, and where each way of using it sits relative to the others. Nothing here gets built yet. That starts in Chapter 2.

## Four things with one name

claude.ai, the API, Claude Code, and Cowork all put you in front of "Claude," and they are not the same tool wearing different clothes — they're four genuinely different levels of control.

claude.ai is chat: you type, Claude replies, in a conversation Anthropic hosts and manages for you. The API is the same underlying model with the interface stripped away — programmatic, fully yours to wire into anything, but you own every piece of plumbing (the conversation history, the retries, the error handling) that claude.ai was quietly doing for you. Claude Code is an agentic command-line tool that operates on a real project on your machine: point it at a repository and it reads files, writes files, runs your tests, and iterates — a coding collaborator, not a chat window. Cowork sits at another point still: a desktop tool for orchestrating tasks and files across a whole working session, which is, incidentally, exactly what's producing the book you're reading.

Knowing which one you're in matters because each hands you a different amount of responsibility. claude.ai hands you almost none — Anthropic runs the conversation for you. The API hands you all of it. Claude Code and Cowork sit in between, automating the plumbing while leaving you in charge of direction. None of these is "the real Claude" and the others simplified versions of it — they're the same model, wrapped at four different levels of raw material versus finished product.

## A spectrum, not a single tool

Zoom in on the coding side of that map and there's a second spectrum worth knowing before you write anything: Copilot → Cursor → Claude Code → the API. Same idea as above — how much of the work is yours versus the tool's — but specifically about building software.

Copilot suggests the next line as you type it: autocomplete with taste, closer to a spellchecker than a collaborator. Cursor is an editor that can act on files you point it at — closer to a very capable find-and-replace. Claude Code is a real step up: it reads your whole project, runs commands, loops on failing tests until they pass, and keeps its own memory of what it's learned about your codebase between sessions. The honest way to think about it is a junior developer you can hand a task to and walk away from, not a smarter autocomplete. The API is the raw engine underneath all three — no assistance at all, just the model, which means when you call it directly you're not using a tool, you're building one.

This book deliberately spends Weeks 1-4 living mostly at the API layer before leaning on Claude Code for real work from Chapter 6 onward. Understanding what's happening underneath is what turns Claude Code from something that feels like magic into something you can actually direct.

## How Claude actually works

One idea explains almost everything that follows: **Claude has no memory of you.** Every API call is a fresh conversation with someone who has perfect recall of only what you just handed them, and nothing else. If a conversation feels like it "remembers" something from five turns ago, that isn't Claude remembering — it's your code resending the entire transcript, every single time, and Claude reading the whole thing before replying. This is statelessness, and it's not a limitation so much as the load-bearing fact everything else in this book sits on top of.

It shows up immediately and concretely once you start making real calls. Send a two-turn conversation and watch the input token count: 42 tokens on the first call, 620 by the second — not because the question got longer, but because the entire first exchange rides along inside the second request. That's context accumulating, turn by turn, and it's the most direct way to feel statelessness rather than just read about it.

A short glossary, each piece simpler than it sounds:

Tokens are the units Claude reads and bills in — not quite words, not quite characters, roughly four characters of English per token, or about three-quarters of a word. Every limit and every dollar is measured in tokens, not words, and it's worth knowing early that output tokens cost several times more than input tokens — the generation side of a request is consistently the expensive line, not the prompt you sent in. `max_tokens` is a hard ceiling on that output, not a suggestion: set it too low and a response truncates mid-sentence with no warning, which is the kind of bug you only need to hit once to remember.

The context window is the total amount of conversation — system prompt, history, and response together — Claude can hold in view for a single call. Think of it as the size of the table you're allowed to spread your notes across; once it's full, something has to come off.

Haiku, Sonnet, and Opus are a tradeoff between speed/cost and capability, not a strict "better" and "worse" ladder. A useful way to hold the three in mind: Haiku is the fast, cheap option for high-volume, low-stakes work — classification, routing, simple extraction. Sonnet is the reliable default that handles most real product work well. Opus is the expensive specialist, reserved for the genuinely hard problem Sonnet can't quite land. Defaulting to Sonnet, dropping to Haiku for volume, and reaching for Opus only when Sonnet actually fails is a real design decision worth making on purpose rather than by habit.

The messages array and the system prompt are how a conversation is actually structured underneath any interface. The system prompt is a standing instruction handed over once, shaping everything Claude does for the rest of the exchange — swap it and the same question gets three completely different answers, because the system prompt is closer to a product's personality than a setting. The messages array is the transcript itself, a plain list alternating user and assistant turns, and multi-turn conversation is nothing more mysterious than you appending to that list and resending the whole thing.

## What's ahead in Part I

This chapter deliberately stops at "what Claude is." Everything that makes it useful comes next, and each piece gets its own real space rather than a rushed mention here: how Claude Code turns a project's memory into a file that actually improves over time (Chapter 2), how to write prompts and structure tool use that get reliable behavior out of the model (Chapters 3 and 4), what changes once responses have to stream to a real user over HTTP instead of print to a terminal (Chapter 5), and how hooks, subagents, and MCP turn Claude Code from an assistant into something closer to infrastructure (Chapter 6). Chapter 7 is the payoff — a real system, built end to end, using everything in between.

## In short

Claude remembers nothing between calls; your code recreates the conversation every time by resending it, and that single fact explains why context accumulates, why caching matters, and why long conversations get expensive. Tokens are what you're actually spending, on both sides of the exchange, with output costing more than input. Model choice is a real tradeoff, not a default setting. And "using Claude" is at least four different things — claude.ai, the API, Claude Code, Cowork — each handing you a different amount of the plumbing to own yourself.

## Try it yourself

Before Chapter 2: make ten API calls, deliberately, not to get anything working but to build intuition. Ask the same question with three different system prompts and watch how differently a "pragmatic solo founder" persona answers versus a "cautious enterprise architect." Run one multi-turn conversation and watch the input token count climb turn over turn. Ask the same question of Haiku and Sonnet and compare what each leaves out. None of this needs to produce anything — it just needs to make statelessness and token cost feel real instead of theoretical before you build something that depends on both.

---
*Source material: `book/sources/week1-4-full-transcript.md` (Week 1, Days 1-3), `CLAUDE.md`.*
