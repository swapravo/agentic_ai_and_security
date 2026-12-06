"""Chapter 2, Topic 16: specialists, each with its own prompt, tools and budget.

A specialist is the Chapter 1 agent with a narrower job. Each run gets a
fresh registry built from its allow-list and a fresh message list, so one
specialist never sees another's context (or another's mistakes).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from reviewer.harness import CONTEXT_LIMIT, Budget, Hooks, Registry, Step, run_agent
from reviewer.prompts import COMPLIANCE_SYSTEM, SECURITY_SYSTEM, make_task
from reviewer.schema import SUBMIT_SPEC, make_validator
from reviewer.tools import make_policy_tool, make_reader, make_tools, policy_sections

SPECIALISTS = {
    "security": {"system": SECURITY_SYSTEM, "tools": ["get_diff", "read_file", "search_code"],
                 "max_steps": 12, "max_tokens": 150_000},
    "compliance": {"system": COMPLIANCE_SYSTEM, "tools": ["get_diff", "read_file", "get_policy"],
                   "max_steps": 10, "max_tokens": 120_000},
}


@dataclass
class RunOptions:
    """Switches the --break demos flip. Defaults are the safe, fixed behaviour."""
    repo: Path | None = None
    caps: bool | None = None          # None: tools.CAPS_ENABLED (on)
    trim: bool = True                 # Chapter 1 context trimming
    bare_policy_miss: bool = False    # get_policy misses say only "not found"
    loop_guard: bool = True           # repeat and cycle detection
    context_limit: int | None = CONTEXT_LIMIT


def require_policy_citation(validate: Callable) -> Callable:
    """Compliance findings must name the policy section they rely on."""
    ids = list(policy_sections())

    def checked(data):
        ok, message = validate(data)
        problems = [] if ok else [message]
        found = data.get("findings") if isinstance(data, dict) else None
        for i, finding in enumerate(found if isinstance(found, list) else []):
            text = finding.get("recommendation", "") if isinstance(finding, dict) else ""
            if not any(section in str(text) for section in ids):
                problems.append(f"findings[{i}].recommendation must cite a policy section ID "
                                f"({', '.join(ids)})")
        return (False, "; ".join(problems)) if problems else (True, "ok")

    return checked


def run_specialist(name: str, commit: str, brief: str, on_step: Callable[[Step], None] | None = None,
                   trace: bool = False, options: RunOptions | None = None,
                   max_tokens: int | None = None) -> dict:
    spec, options = SPECIALISTS[name], options or RunOptions()
    pool = {tool.name: tool for tool in make_tools(commit, options.repo, caps=options.caps)}
    pool["get_policy"] = make_policy_tool(options.bare_policy_miss)

    registry = Registry()  # fresh per run: only this specialist's tools
    for tool_name in spec["tools"]:
        registry.register(pool[tool_name])
    allowed = set(spec["tools"])
    hooks = Hooks(allowed) if options.loop_guard else \
        Hooks(allowed, max_repeats=10**9, detect_cycles=False)

    validate = make_validator(make_reader(commit, options.repo))
    if name == "compliance":
        validate = require_policy_citation(validate)
    budget = Budget(max_steps=spec["max_steps"],
                    max_tokens=min(spec["max_tokens"], max_tokens or spec["max_tokens"]))
    task = make_task(commit) + (f"\n\nBrief from the planner: {brief}" if brief else "")

    run = run_agent(spec["system"], task, registry, SUBMIT_SPEC, validate, budget, hooks,
                    on_step=on_step, trace=trace, trim_keep=4 if options.trim else None,
                    context_limit=options.context_limit)
    return {"specialist": name, "stop_reason": run.stop_reason, "report": run.report,
            "tokens": run.tokens, "detail": run.detail}
