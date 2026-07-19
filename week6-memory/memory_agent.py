"""
week6-memory/memory_agent.py

Memory-augmented ReAct agent.

Extends the ReAct pattern from week5-agents/react_agent.py with two
new tools (remember, recall) that read/write a persistent MemoryStore.

Additional capabilities:
  - _inject_memory_context: primes the system prompt with relevant memories
  - _auto_save_observation: a background Haiku call that decides whether
    each observation is worth keeping in long-term memory

Run from repo root:
    source venv/bin/activate
    python week6-memory/memory_agent.py
"""

import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path

# ── path setup ────────────────────────────────────────────────────────────────
# week2-streaming: APIClient, agent_utils
# week5-agents:   react_agent (tool implementations, _TOOL_DOCS)
# this file's dir: memory_store
_REPO_ROOT = Path(__file__).parent.parent.resolve()
sys.path.insert(0, str(_REPO_ROOT / "week2-streaming"))
sys.path.insert(0, str(_REPO_ROOT / "week5-agents"))
sys.path.insert(0, str(Path(__file__).parent.resolve()))

from modules.api_client import APIClient, APIError       # noqa: E402
from modules.agent_utils import (                        # noqa: E402
    parse_agent_response, parse_action,
    detect_stuck, reflect_on_observation,
)
from memory_store import MemoryStore                     # noqa: E402
from episode_store import EpisodeStore                   # noqa: E402
from episode_extractor import EpisodeExtractor           # noqa: E402
from fact_store import FactStore                         # noqa: E402
from fact_extractor import FactExtractor                 # noqa: E402
import react_agent as _react                            # noqa: E402

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)

_HAIKU_MODEL = "claude-haiku-4-5-20251001"

# Max chars of memory/episode context injected into the system prompt.
# Episodes get priority; memory fills the remainder.
_MAX_INJECTION_CHARS = 2000


# ── memory tool implementations ───────────────────────────────────────────────

def remember(fact: str, memory_store: MemoryStore) -> str:
    """Save an important fact to long-term memory."""
    mid = memory_store.save(
        fact,
        metadata={"source": "agent", "timestamp": datetime.utcnow().isoformat()},
    )
    return f"Remembered: '{fact}' (id: {mid[:8]})"


def recall(query: str, memory_store: MemoryStore) -> str:
    """Search long-term memory for information relevant to a query."""
    results = memory_store.search(query, k=3)
    if not results:
        return "No relevant memories found."
    return memory_store.format_for_prompt(results)


def lookup_fact(entity: str, attribute: str, fact_store: FactStore) -> str:
    """Look up a specific structured fact about an entity."""
    facts = fact_store.search_by_entity_attribute(entity, attribute)
    if not facts:
        return f"No fact found for {entity}.{attribute}"
    f = facts[0]
    return f"{entity}.{attribute} = {f.value} [confidence: {f.confidence}]"


# ── MemoryAgent ───────────────────────────────────────────────────────────────

class MemoryAgent:
    """
    ReAct agent augmented with persistent long-term memory.

    Wraps the react_agent pattern and injects two new tools — remember() and
    recall() — backed by a ChromaDB MemoryStore. Also primes each run with
    relevant memories and optionally auto-saves observations via Haiku.
    """

    def __init__(
        self,
        memory_store: MemoryStore,
        model: str = "claude-sonnet-4-5",
        max_steps: int = 8,
        auto_save_threshold: float = 0.3,
        episode_store: EpisodeStore | None = None,
        fact_store: FactStore | None = None,
        fact_extractor: FactExtractor | None = None,
    ) -> None:
        """
        Initialise the memory-augmented ReAct agent.

        Args:
            memory_store:        Persistent MemoryStore instance.
            model:               Sonnet model id for the main ReAct loop.
            max_steps:           Hard ceiling on loop iterations.
            auto_save_threshold: Reserved similarity threshold (0–1) for
                                 future deduplication logic.
            episode_store:       Optional EpisodeStore for cross-session
                                 episodic memory. If provided, past runs are
                                 injected into the system prompt and each
                                 completed run is saved as an episode.
            fact_store:          Optional FactStore for structured
                                 entity-attribute-value facts. If provided,
                                 facts are extracted from each observation and
                                 injected into the system prompt.
            fact_extractor:      Optional FactExtractor. Created automatically
                                 with default settings if fact_store is provided
                                 and this is omitted.
        """
        self.memory_store = memory_store
        self.model = model
        self.max_steps = max_steps
        self.auto_save_threshold = auto_save_threshold
        self._episode_store = episode_store
        self._episode_extractor = EpisodeExtractor() if episode_store is not None else None
        self._fact_store = fact_store
        self._fact_extractor = (
            fact_extractor if fact_extractor is not None
            else FactExtractor() if fact_store is not None
            else None
        )

        self._client = APIClient(model=model)
        self._haiku_client = APIClient(model=_HAIKU_MODEL)

        # Closures inject memory_store so callers pass only the tool argument.
        self._tool_functions: dict[str, callable] = {
            "get_current_time": _react.get_current_time,
            "calculate":        _react.calculate,
            "read_file":        _react.read_file,
            "word_count":       _react.word_count,
            "remember": lambda fact:  remember(fact,  self.memory_store),
            "recall":   lambda query: recall(query, self.memory_store),
            "lookup_fact": lambda arg: (
                lookup_fact(*arg.split(".", 1), self._fact_store)
                if self._fact_store is not None
                else "Error: no fact store configured"
            ),
        }

    # ── memory context injection ──────────────────────────────────────────────

    def _inject_fact_context(self, goal: str) -> str:
        """
        Return formatted structured facts relevant to goal.

        Args:
            goal: The user's current question or task.

        Returns:
            Formatted fact string (no header), or "" if no fact store or no hits.
        """
        if self._fact_store is None:
            return ""
        facts = self._fact_store.search_facts(goal, k=5)
        if not facts:
            return ""
        return self._fact_store.format_facts_for_prompt(facts)

    def _inject_memory_context(self, goal: str) -> str:
        """
        Return formatted semantic (text) memories relevant to goal.

        Args:
            goal: The user's current question or task.

        Returns:
            Formatted memory string (no header), or "" if no relevant memories.
        """
        if self.memory_store.count() == 0:
            return ""
        results = self.memory_store.search(goal, k=3)
        relevant = [r for r in results if (1 - r["distance"]) > 0.15]
        if not relevant:
            return ""
        return "Relevant context from memory:\n" + self.memory_store.format_for_prompt(relevant)

    # ── episode context injection ─────────────────────────────────────────────

    def _inject_episode_context(self, goal: str) -> str:
        """
        Search episodic memory for past runs similar to the current goal.

        Args:
            goal: The user's current question or task.

        Returns:
            Formatted string for system prompt injection, or "" if no episode
            store is configured or no similar past runs exist.
        """
        if self._episode_store is None:
            return ""
        episodes = self._episode_store.search_episodes(goal, k=2)
        if not episodes:
            return ""
        return self._episode_store.format_episodes_for_prompt(episodes)

    # ── auto-save observation ─────────────────────────────────────────────────

    def _auto_save_observation(
        self, observation: str, step_description: str
    ) -> bool:
        """
        Ask Haiku whether an observation is worth saving to long-term memory.

        Args:
            observation:      The tool output from the current ReAct step.
            step_description: Human-readable label of what was done this step.

        Returns:
            True if the observation was saved, False if skipped.
        """
        prompt = (
            f"Should this observation be saved to long-term memory?\n"
            f"Step goal: {step_description}\n"
            f"Observation: {observation[:300]}\n\n"
            f"Save if: it's a reusable fact, user preference, or research conclusion.\n"
            f"Skip if: it's a calculation step, error message, or file read content "
            f"(too long/specific).\n\n"
            f"Reply with only: SAVE or SKIP\n"
            f"Reason: <one sentence>"
        )
        try:
            text, _ = self._haiku_client.complete(
                system="You decide whether agent observations are worth saving to memory.",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=64,
                use_cache=False,
            )
            if text.strip().upper().startswith("SAVE"):
                self.memory_store.save(
                    observation,
                    metadata={"source": "auto", "step": step_description},
                )
                return True
        except Exception as exc:
            logger.warning("_auto_save_observation failed: %s", exc)
        return False

    # ── system prompt ─────────────────────────────────────────────────────────

    def _build_system_prompt(self, goal: str, memory_context: str) -> str:
        """Build the system prompt with memory tools and injected context."""
        return f"""\
You are a research agent with long-term memory. Your goal: {goal}

Think step by step. Use tools to gather information. When you have enough, give a final answer.

{_react._TOOL_DOCS}

Memory tools:
  remember("Paris is the capital of France") — save a fact to long-term memory
  recall("capital of France")                — search memory for relevant facts
  lookup_fact("samuel.timezone")             — look up a specific attribute of an
                                               entity (format: "entity.attribute")

Before using external tools, check if you already know the answer with recall().
Use remember() when you discover facts worth keeping across sessions.

Structure EVERY response as exactly one of these two formats:

Format A — when you need to use a tool:
<thought>your reasoning about what to do next</thought>
<action>tool_name("argument")</action>

Format B — when you have enough information to answer:
<thought>your reasoning about why you have enough information</thought>
<final>your complete answer to the original goal</final>

Rules:
  - Always include <thought> before <action> or <final> — never skip it.
  - One <action> per response. Never request two tools at once.
  - If a tool returns an error, reason about it in <thought> and try a different approach.
  - Never invent or assume tool results — only use what OBSERVATION gives you.
  - If the goal has multiple parts, answer every part before switching to Format B.
  - When you have enough information to answer ALL parts of the goal, use Format B.{memory_context}"""

    # ── response parser ───────────────────────────────────────────────────────

    def _parse_response(
        self, text: str
    ) -> tuple[str | None, str | None, str | None, str | None]:
        """Parse a ReAct XML response into (thought, tool_name, tool_arg, final)."""
        parsed     = parse_agent_response(text)
        thought    = parsed["thought"]
        action_raw = parsed["action"]
        final      = parsed["final"]

        if final is not None:
            return thought, None, None, final

        if action_raw is not None:
            result = parse_action(action_raw)
            if result is not None:
                return thought, result[0], result[1], None

        if thought is None and action_raw is None and final is None:
            return None, None, None, None

        return thought, None, None, None

    # ── ReAct loop ────────────────────────────────────────────────────────────

    def run(self, goal: str) -> str:
        """
        Run the memory-augmented ReAct loop for a single user goal.

        Follows the same pattern as react_agent.run_react_loop():
          1. THINK   — Sonnet outputs THOUGHT + ACTION or FINAL.
          2. ACT     — execute the tool (including remember/recall).
          3. OBSERVE — record the result.
          4. REFLECT — Haiku evaluates; auto-saves non-memory observations.
          5. LOOP    — repeat until FINAL, stuck, or max_steps.

        Fresh history per call — never reuse across goals (Day 1 lesson).

        Args:
            goal: The user's original question or task.

        Returns:
            The final answer string, or "" if no FINAL was reached.
        """
        if not goal.strip():
            print("[SKIP] Empty goal — nothing to do.")
            return ""

        # 1. Build context blocks. Priority: facts > episodes > text memories.
        fact_context    = self._inject_fact_context(goal)
        episode_context = self._inject_episode_context(goal)
        text_context    = self._inject_memory_context(goal)

        # Enforce injection budget — truncate lowest-priority blocks first.
        _NOTICE = "\n[Memory context truncated — showing most relevant]"

        def _alloc(text: str, budget: int) -> tuple[str, int]:
            """Consume up to budget chars; append notice and zero budget if over."""
            if not text:
                return text, budget
            if len(text) <= budget:
                return text, budget - len(text)
            return text[:budget] + _NOTICE, 0

        fact_context,    remaining = _alloc(fact_context,    _MAX_INJECTION_CHARS)
        episode_context, remaining = _alloc(episode_context, remaining)
        text_context,    _         = _alloc(text_context,    remaining)

        if fact_context:
            print("[MEMORY] Injecting structured facts from fact store.")
        if episode_context:
            print("[EPISODE] Injecting context from past similar runs.")
        if text_context:
            print("[MEMORY] Injecting relevant context from text memory.")

        # Build system prompt and append each context block with a header.
        system = self._build_system_prompt(goal, "")
        if fact_context:
            system += f"\n\nKnown facts:\n{fact_context}"
        if episode_context:
            system += f"\n\nPast relevant runs:\n{episode_context}"
        if text_context:
            system += f"\n\nRelevant context from memory:\n{text_context}"

        # Fresh history per goal — never share state across goals.
        history: list[dict] = [{"role": "user", "content": goal}]
        seen_actions: list[tuple[str, str]] = []
        total_in    = 0
        total_out   = 0
        haiku_in    = 0
        haiku_out   = 0
        final_answer       = ""
        all_observations:  list[str] = []
        all_tools_used:    list[str] = []
        start_time         = time.time()

        for step in range(1, self.max_steps + 1):
            print(f"\n--- Step {step} ---")

            # ── THINK ────────────────────────────────────────────────────────
            response_text, usage = self._client.complete(
                system=system,
                messages=history,
                max_tokens=2048,
            )
            total_in  += usage["input_tokens"]
            total_out += usage["output_tokens"]

            thought, tool_name, tool_arg, final = self._parse_response(response_text)

            # Graceful degradation: no XML tags — treat raw response as answer.
            if thought is None and tool_name is None and final is None:
                print("[PARSE] No XML tags found, treating as direct answer.")
                final_answer = response_text.strip()
                break

            if thought:
                print(f"THOUGHT: {thought}")

            # ── FINAL ────────────────────────────────────────────────────────
            if final is not None:
                print(f"FINAL: {final}")
                final_answer = final
                break

            # ── ACT ──────────────────────────────────────────────────────────
            print(f'ACTION: {tool_name}("{tool_arg}")')

            if detect_stuck(seen_actions, tool_name, tool_arg):
                print("[STUCK] Same action repeated. Stopping.")
                break
            seen_actions.append((tool_name, tool_arg))

            fn = self._tool_functions.get(tool_name)
            if fn is None:
                observation = f"Error: unknown tool '{tool_name}'"
            else:
                observation = fn(tool_arg)

            # ── OBSERVE ──────────────────────────────────────────────────────
            print(f"OBSERVATION: {observation}")
            all_observations.append(observation)
            all_tools_used.append(tool_name)

            # Extract structured facts from non-trivial tool observations.
            if (
                self._fact_store is not None
                and self._fact_extractor is not None
                and tool_name not in ("remember", "recall", "lookup_fact")
                and observation.strip()
            ):
                self._fact_extractor.extract_and_save(
                    observation,
                    self._fact_store,
                    source=f"step_{step}",
                )

            # ── REFLECT ──────────────────────────────────────────────────────
            action_str = f'{tool_name}("{tool_arg}")'
            sufficient, missing, suggestion, reflect_usage = reflect_on_observation(
                goal=goal,
                step_num=step,
                action_taken=action_str,
                observation=observation,
                steps_remaining=self.max_steps - step,
                haiku_client=self._haiku_client,
            )
            haiku_in  += reflect_usage["input_tokens"]
            haiku_out += reflect_usage["output_tokens"]

            inject_context = ""
            if sufficient == "no" and (self.max_steps - step) > 1:
                print(f"[REFLECT] Observation insufficient: {missing}")
                print(f"          Revising next action: {suggestion}")
                inject_context = f"\n[REFLECT] Note for next step: {suggestion}"
            else:
                print("[REFLECT] Observation confirmed sufficient.")

            # Auto-save observations (skip memory tool results to avoid clutter).
            if tool_name not in ("remember", "recall"):
                saved = self._auto_save_observation(observation, action_str)
                if saved:
                    print("[AUTO-SAVE] Observation saved to long-term memory.")

            history.append({"role": "assistant", "content": response_text})
            obs_content = f"OBSERVATION: {observation}"
            if inject_context:
                obs_content += inject_context
            history.append({"role": "user", "content": obs_content})

        else:
            print(f"\n[MAX STEPS] Reached {self.max_steps} steps without a FINAL answer.")

        duration     = time.time() - start_time
        total_tokens = total_in + total_out + haiku_in + haiku_out
        success      = bool(final_answer)

        if self._episode_store is not None and self._episode_extractor is not None:
            try:
                episode = self._episode_extractor.create_episode(
                    goal=goal,
                    observations=all_observations,
                    tools_used=all_tools_used,
                    final_answer=final_answer,
                    steps_taken=step,
                    duration_seconds=duration,
                    total_tokens=total_tokens,
                    success=success,
                )
                self._episode_store.save_episode(episode)
                print(f"[EPISODE SAVED] {episode.episode_id[:8]}...")
            except Exception as exc:
                logger.warning("Episode save failed: %s", exc)

        print(
            f"\n[TOKENS] Sonnet — input={total_in}  output={total_out}"
            f"  total={total_in + total_out}"
        )
        print(
            f"[TOKENS] Haiku  — input={haiku_in}  output={haiku_out}"
            f"  total={haiku_in + haiku_out}"
        )
        return final_answer


# ── interactive CLI ───────────────────────────────────────────────────────────

def main() -> None:
    """Run the interactive memory-augmented ReAct agent CLI."""
    persist_dir   = str(_REPO_ROOT / "data" / "memory")
    episodes_dir  = str(_REPO_ROOT / "data" / "episodes")
    facts_dir     = str(_REPO_ROOT / "data" / "facts")
    memory_store  = MemoryStore(persist_directory=persist_dir)
    episode_store = EpisodeStore(persist_directory=episodes_dir)
    fact_store    = FactStore(persist_directory=facts_dir)
    agent = MemoryAgent(
        memory_store=memory_store,
        episode_store=episode_store,
        fact_store=fact_store,
    )

    print("Memory ReAct Agent")
    print("Tools: get_current_time, calculate, read_file, word_count, remember, recall, lookup_fact")
    print(f"Memory:   {memory_store.count()} memories loaded from {persist_dir}")
    print(f"Episodes: {episode_store._collection.count()} episodes loaded from {episodes_dir}")
    print(f"Facts:    {fact_store._collection.count()} facts loaded from {facts_dir}")
    print("Type 'quit' to exit.\n")

    while True:
        try:
            goal = input("Goal: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break

        if not goal:
            continue
        if goal.lower() in {"quit", "exit"}:
            break

        try:
            agent.run(goal)
        except APIError as exc:
            print(f"[API ERROR] {exc}")
        except Exception as exc:
            print(f"[ERROR] {exc}")

        print()


if __name__ == "__main__":
    main()
