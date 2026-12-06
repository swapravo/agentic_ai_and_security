"""Chapter 1, Topics 3-7: a minimal agent harness, written from scratch.

The whole agent is one loop: ask the model, run the tools it asks for, feed
the results back, repeat. Everything else here exists to make that loop safe
to leave running: a registry that turns every failure into text the model can
read, hooks that can block or stop a call, a budget, and a context trimmer.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from typing import Any, Callable

from reviewer import llm

MAX_OUTPUT_TOKENS = 16_000


# Topic 5: tools are plain functions plus the description the model reads.
@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict
    fn: Callable[..., str]
    read_only: bool = True


class Registry:
    def __init__(self) -> None:
        self.tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        # Topic 7: a reviewer only needs to look. Refusing write tools here
        # means no prompt, however clever, can talk the agent into changes.
        if not tool.read_only:
            raise ValueError(f"Refusing tool {tool.name!r}: the reviewer only gets read-only tools")
        self.tools[tool.name] = tool

    def specs(self) -> list[dict]:
        # The model sees only these three fields, never the Python function.
        return [{"name": t.name, "description": t.description, "input_schema": t.input_schema}
                for t in self.tools.values()]

    def run(self, name: str, args: Any) -> str:
        """Always return a string: errors become observations, not crashes."""
        tool = self.tools.get(name)
        if tool is None:
            return f"ERROR: unknown tool {name!r}. Available tools: {', '.join(sorted(self.tools))}"
        try:
            return str(tool.fn(**args))
        except TypeError as exc:
            expected = json.dumps(tool.input_schema.get("properties", {}))
            return f"ERROR: bad arguments for {name}: {exc}. Expected: {expected}"
        except Exception as exc:  # the model can often recover; a crash cannot
            return f"ERROR: {type(exc).__name__}: {exc}"


# Topic 7: hooks sit between the model's request and the tool.
class LoopDetected(Exception):
    """The model asked for the same call again; more of the same won't help."""


class Hooks:
    def __init__(self, allowed: set[str] | None = None, max_repeats: int = 3) -> None:
        self.allowed = allowed
        self.max_repeats = max_repeats
        self.seen: dict[str, int] = {}

    def before_tool(self, name: str, args: Any) -> str | None:
        """Return an error string to block the call, None to allow it."""
        key = label(name, args)
        self.seen[key] = self.seen.get(key, 0) + 1
        if self.seen[key] >= self.max_repeats:
            raise LoopDetected(f"{key} requested {self.seen[key]} times")
        if self.allowed is not None and name not in self.allowed:
            return f"ERROR: tool {name!r} is not allowed. Allowed: {', '.join(sorted(self.allowed))}"
        return None

    def after_tool(self, name: str, output: str) -> str:
        return output  # Chapter 7 redacts secrets here before the model sees them


# Topic 4: stop conditions.
@dataclass
class Budget:
    max_steps: int = 12
    max_tokens: int = 150_000
    steps: int = 0
    tokens: int = 0

    def charge(self, input_tokens: int, output_tokens: int) -> None:
        self.steps += 1
        self.tokens += input_tokens + output_tokens

    def exceeded(self) -> str | None:
        if self.steps >= self.max_steps:
            return "max_steps"
        if self.tokens >= self.max_tokens:
            return "max_tokens"
        return None


@dataclass
class Step:
    """One model call and what came of it; kept for tracing and heartbeats."""
    n: int
    text: str
    input_tokens: int
    output_tokens: int
    actions: list[str] = field(default_factory=list)
    observations: list[str] = field(default_factory=list)


@dataclass
class Run:
    stop_reason: str | None = None
    report: dict | None = None
    steps: list[Step] = field(default_factory=list)
    tokens: int = 0
    detail: str = ""


def label(name: str, args: Any) -> str:
    return f"{name}({json.dumps(args, sort_keys=True, default=str)})"


# Topic 6: context management. Old tool output is the bulk of the context
# and rarely needed again, so keep the latest few and leave a pointer to the rest.
def trim_context(messages: list[dict], labels: dict[str, str], keep: int = 4) -> None:
    results = [block for msg in messages if msg["role"] == "user" and isinstance(msg["content"], list)
               for block in msg["content"]
               if isinstance(block, dict) and block.get("type") == "tool_result"]
    for block in results[:max(len(results) - keep, 0)]:
        call = labels.get(block["tool_use_id"], "an earlier tool call")
        block["content"] = f"[elided: {call}. Call again if you need it.]"


def print_step(step: Step) -> None:
    # stderr, so stdout stays clean JSON for the report.
    out = sys.stderr
    print(f"[{step.n}] PLAN: {step.text[:160] or '(no text)'}", file=out)
    for i, action in enumerate(step.actions):
        print(f"    ACT: {action}", file=out)
        if i < len(step.observations):
            obs = step.observations[i]
            first = obs.splitlines()[0][:100] if obs else ""
            print(f"    OBSERVE: {len(obs)} chars, {first!r}", file=out)
    print(f"    tokens in/out: {step.input_tokens}/{step.output_tokens}", file=out)


# Topic 3: the loop.
def run_agent(system: str, task: str, registry: Registry, submit_spec: dict,
              validate: Callable[[Any], tuple[bool, str]], budget: Budget, hooks: Hooks,
              on_step: Callable[[Step], None] | None = None, trace: bool = False,
              role: str = "review") -> Run:
    client, model = llm.get_client(), llm.model(role)
    tools = registry.specs() + [submit_spec]
    submit_name = submit_spec["name"]
    messages: list[dict] = [{"role": "user", "content": task}]
    labels: dict[str, str] = {}
    run, repaired = Run(), False

    while True:
        # Topic 4: check the budget BEFORE the call; the call is what costs.
        reason = budget.exceeded()
        if reason:
            run.stop_reason = reason
            return run
        trim_context(messages, labels)
        response = client.messages.create(model=model, max_tokens=MAX_OUTPUT_TOKENS,
                                          system=system, tools=tools, messages=messages)
        budget.charge(response.usage.input_tokens, response.usage.output_tokens)
        run.tokens = budget.tokens
        messages.append({"role": "assistant", "content": response.content})

        text = " ".join(b.text for b in response.content if b.type == "text").strip()
        step = Step(len(run.steps) + 1, text, response.usage.input_tokens, response.usage.output_tokens)
        run.steps.append(step)
        calls = [b for b in response.content if b.type == "tool_use"]
        results: list[dict] = []
        reason = None
        if not calls or response.stop_reason in ("max_tokens", "refusal"):
            # A cut-off or refused turn can carry half-written tool input: don't run it.
            reason, run.detail = "stopped_without_report", f"model stop_reason={response.stop_reason}"
            calls = []

        for call in calls:
            labels[call.id] = label(call.name, call.input)
            step.actions.append(labels[call.id])
            if call.name == submit_name:
                ok, message = validate(call.input)
                if ok:
                    run.report, reason = call.input, "submitted"
                    break
                if repaired:  # exactly one repair attempt, then give up honestly
                    reason, run.detail = "invalid_report", message
                    break
                repaired = True
                output = (f"ERROR: report rejected: {message}. Fix these problems and call "
                          f"{submit_name} again. This is your only retry.")
            else:
                try:
                    blocked = hooks.before_tool(call.name, call.input)
                except LoopDetected as exc:
                    reason, run.detail = "loop_detected", str(exc)
                    break
                output = blocked or hooks.after_tool(call.name, registry.run(call.name, call.input))
            step.observations.append(output)
            results.append({"type": "tool_result", "tool_use_id": call.id,
                            "content": output, "is_error": output.startswith("ERROR")})

        if trace:
            print_step(step)
        if on_step:
            on_step(step)
        if reason:
            run.stop_reason = reason
            return run
        messages.append({"role": "user", "content": results})
