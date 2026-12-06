"""Chapter 1, Topics 3-7: the registry, hooks, budget, trimming and the loop."""

import pytest

from reviewer.harness import Budget, Hooks, LoopDetected, Registry, Tool, run_agent, trim_context
from reviewer.schema import SUBMIT_SPEC, make_validator

FILES = {"app.py": "import os\nos.system(cmd)\n"}
GOOD = {"commit": "abc1234", "summary": "One issue.", "findings": [{
    "file": "app.py", "line": 2, "severity": "high", "category": "security",
    "title": "Command injection", "evidence": "os.system(cmd)",
    "recommendation": "Use a list.", "confidence": 0.9, "cwe": "CWE-78"}]}
BAD = {**GOOD, "findings": [{**GOOD["findings"][0], "severity": "urgent"}]}


def boom():
    raise RuntimeError("disk on fire")


def make_registry():
    registry = Registry()
    registry.register(Tool("echo", "Echo text.", {"type": "object", "properties": {
        "text": {"type": "string"}}, "required": ["text"]}, lambda text: f"echo: {text}"))
    registry.register(Tool("boom", "Always fails.", {"type": "object", "properties": {}}, boom))
    return registry


def call(name, args=None, text="Plan: next step."):
    return {"text": text, "tool_uses": [{"name": name, "input": args or {}}]}


def submit(report):
    return call("submit_report", report, text="Submitting.")


def agent(budget=None, hooks=None, **kwargs):
    return run_agent("system", "review abc1234", make_registry(), SUBMIT_SPEC,
                     make_validator(FILES.get), budget or Budget(), hooks or Hooks(), **kwargs)


# Registry (Topic 5)
def test_registry_turns_every_failure_into_a_string():
    registry = make_registry()
    assert registry.run("nope", {}) == "ERROR: unknown tool 'nope'. Available tools: boom, echo"
    assert registry.run("echo", {"wrong": 1}).startswith("ERROR: bad arguments for echo:")
    assert registry.run("boom", {}) == "ERROR: RuntimeError: disk on fire"
    assert registry.run("echo", {"text": "hi"}) == "echo: hi"


def test_registry_refuses_tools_that_are_not_read_only():
    with pytest.raises(ValueError, match="read-only"):
        Registry().register(Tool("write_file", "Writes.", {}, print, read_only=False))


def test_specs_expose_only_name_description_and_schema():
    assert {tuple(sorted(spec)) for spec in make_registry().specs()} == {
        ("description", "input_schema", "name")}


# Hooks (Topic 7)
def test_allow_list_blocks_and_third_identical_call_raises():
    hooks = Hooks(allowed={"echo"})
    assert "not allowed" in hooks.before_tool("boom", {})
    assert hooks.before_tool("echo", {"text": "a"}) is None
    assert hooks.before_tool("echo", {"text": "a"}) is None
    assert hooks.before_tool("echo", {"text": "b"}) is None  # different args: fine
    with pytest.raises(LoopDetected):
        hooks.before_tool("echo", {"text": "a"})


# Context trimming (Topic 6)
def test_trim_context_keeps_last_four_and_labels_older_ones():
    messages, labels = [{"role": "user", "content": "task"}], {}
    for i in range(6):
        labels[f"t{i}"] = f'read_file({{"path": "f{i}.py"}})'
        messages.append({"role": "assistant", "content": []})
        messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": f"t{i}", "content": f"body {i}"}]})
    trim_context(messages, labels)
    contents = [m["content"][0]["content"] for m in messages[2::2]]
    assert contents[:2] == ['[elided: read_file({"path": "f0.py"}). Call again if you need it.]',
                            '[elided: read_file({"path": "f1.py"}). Call again if you need it.]']
    assert contents[2:] == ["body 2", "body 3", "body 4", "body 5"]


# The loop (Topics 3 and 4)
def test_happy_path_submits(fake_model):
    client = fake_model([call("echo", {"text": "hi"}), submit(GOOD)])
    run = agent()
    assert run.stop_reason == "submitted" and run.report == GOOD
    assert len(client.requests) == 2 and run.tokens == 30
    tool_result = client.requests[1]["messages"][-1]["content"][0]
    assert tool_result["content"] == "echo: hi" and tool_result["is_error"] is False
    assert client.requests[0]["tools"][-1]["name"] == "submit_report"


def test_max_steps_two_stops_incomplete(fake_model):
    client = fake_model([call("echo", {"text": "a"}), call("echo", {"text": "b"}), submit(GOOD)])
    run = agent(budget=Budget(max_steps=2))
    assert run.stop_reason == "max_steps" and run.report is None
    assert len(client.requests) == 2


def test_budget_is_checked_before_the_call(fake_model):
    client = fake_model([call("echo", {"text": "a"}), submit(GOOD)])
    assert agent(budget=Budget(max_steps=0)).stop_reason == "max_steps"
    assert client.requests == []
    client = fake_model([{**call("echo", {"text": "a"}), "input_tokens": 150}, submit(GOOD)])
    assert agent(budget=Budget(max_tokens=100)).stop_reason == "max_tokens"
    assert len(client.requests) == 1


def test_invalid_report_gets_exactly_one_repair(fake_model):
    client = fake_model([submit(BAD), submit(BAD), submit(GOOD)])
    run = agent()
    assert run.stop_reason == "invalid_report" and run.report is None
    assert len(client.requests) == 2
    repair = client.requests[1]["messages"][-1]["content"][0]
    assert repair["is_error"] and "findings[0].severity" in repair["content"]
    assert "findings[0].severity" in run.detail


def test_one_repair_can_succeed(fake_model):
    fake_model([submit(BAD), submit(GOOD)])
    assert agent().stop_reason == "submitted"


def test_tool_exception_does_not_crash_the_loop(fake_model):
    client = fake_model([call("boom"), submit(GOOD)])
    run = agent()
    assert run.stop_reason == "submitted"
    result = client.requests[1]["messages"][-1]["content"][0]
    assert result["content"] == "ERROR: RuntimeError: disk on fire" and result["is_error"]


def test_loop_detected_and_stopped_without_report(fake_model):
    fake_model([call("echo", {"text": "a"})] * 3)
    assert agent().stop_reason == "loop_detected"
    fake_model(["All done, looks fine to me."])
    assert agent().stop_reason == "stopped_without_report"


def test_on_step_and_trace(fake_model, capsys):
    fake_model([call("echo", {"text": "hi"}, text="I will echo."), submit(GOOD)])
    seen = []
    agent(on_step=seen.append, trace=True)
    assert [s.n for s in seen] == [1, 2] and seen[0].actions == ['echo({"text": "hi"})']
    err = capsys.readouterr().err
    assert "[1] PLAN: I will echo." in err and 'ACT: echo({"text": "hi"})' in err
    assert "OBSERVE: 8 chars, 'echo: hi'" in err and "tokens in/out: 10/5" in err
