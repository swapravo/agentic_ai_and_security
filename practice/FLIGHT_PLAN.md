# Flight plan: run and understand the course offline

Checked on this Mac on 14 Dec 2026 with offline flags set and no API key.

## What works with no internet

| Works on the plane | Count | Why |
|---|---|---|
| Test suite (`pytest`) | 365 pass, 3 skip | Uses `tests/fakes.py`: a scripted model, an in-memory knowledge base |
| Offline demos | 14 of 25 | Use a scripted FakeClient, local models, or Temporal's cached test server |
| OpenMed tour (`practice/`) | all of it | Its three models are in `~/.cache/huggingface` |

| Does NOT work on the plane | Why |
|---|---|
| ch1 d01, d02, d03, d07 · ch2 d01, d02 · ch5 d02 · ch6 d01 · `reviewer.run_review` | Call the real Anthropic API. Also: there is no `.env` yet |
| ch3 d01, d03 (crash/resume, retry backoff) | Need `temporal server start-dev`; the `temporal` CLI is not installed |
| ch8 d01, d03 (chunking, erasure) | Need the pgvector container; the image is not pulled |
| ch6 Langfuse UI | Images not pulled, and d01 needs the API anyway |
| Claude Code itself | Needs the internet. Everything below has to stand on its own |

Two things to know:

- Temporal's test server is cached at
  `$TMPDIR/temporal-test-server-sdk-python-1.37.0`. macOS clears files in
  `$TMPDIR` that go about 3 days without use, and a reboot can clear it too.
  It was used on 14 Dec, so it is safe for the flight. Do not reboot before
  you fly.
- LangGraph is not in this repo. `CLAUDE.md` rules out agent frameworks on
  purpose, so there is nothing to run for it offline.

## On the plane

Before takeoff, open a terminal in the repo root and run this once:

```bash
cd ~/Documents/projects/agentic_ai_and_security
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
```

### Loop for each chapter (about 30-45 min each)

1. **Read** `demos/chN/README.md` (2 min).
2. **Run** the chapter's demos:
   `.venv/bin/python practice/flight.py chN`. Before each demo it prints what
   to watch for, then runs it, then waits for you.
3. **Read the real code** the demo exercises (files listed below).
4. **Break it on purpose** (the exercise below), rerun, and see what changes.
5. **Prove it with tests**: `.venv/bin/python -m pytest tests/<file> -v`.
6. **Undo**: `git diff` to see what you changed, then
   `git checkout -- <file>`.

### Chapter by chapter

**Ch1: the agent loop** · demos d04, d05, d06
- Read: `reviewer/harness.py` (the loop), `reviewer/tools.py` (path guard),
  `reviewer/schema.py` (validator).
- Exercise: in `reviewer/tools.py`, `safe_path()` refuses anything outside the
  repo (`is_relative_to`). Make it skip that check. Rerun d06 and watch which refusal disappears. Then run
  `pytest tests/test_tools.py` and see which test catches it.
- Ask yourself: why does an ERROR string go back to the model instead of an
  exception?

**Ch2: multi-agent** · demo d03 (runs with a fake model offline)
- Read: `reviewer/planner.py`, `reviewer/specialists.py`,
  `reviewer/verifier.py`, `reviewer/merge.py`.
- Exercise: trace one finding from specialist to verifier to merge on paper.
  What does the verifier get to see, and what is kept from it (see d01's
  docstring: the rubber stamp)?
- Tests: `test_planner.py`, `test_verifier.py`, `test_merge.py`.

**Ch3: Temporal (durable execution)** · demo d02 offline
- Mental model: a **workflow** is deterministic code that only makes
  decisions. **Activities** do the real work (model calls, git, I/O). Temporal
  records every decision in a **history**. After a crash, a new worker
  **replays** the workflow code against that history to rebuild its state, and
  activities that already finished are not run again.
- Read, in this order: `docs/ch3_lab.md`, `reviewer/temporal/workflow.py`
  (`RetryPolicy`, timeouts, heartbeats), `reviewer/temporal/activities.py`,
  `worker.py`, `signal.py` (human approval).
- Exercise: in `demos/ch3/d02_nondeterminism.py`, change `FixedSampler` to
  use `random.randint` like the buggy one and rerun. Then think about why
  `datetime.now()` in a workflow is the same bug.
- Tests with Temporal's time-skipping server (offline):
  `pytest tests/test_temporal_workflow.py tests/test_temporal_activities.py -v`.
- d01 (crash a worker mid-run) and d03 (backoff 2s, 4s, 8s) need
  `brew install temporal` before the flight.

**Ch4: MCP** · demos d01, d02, d03
- d01 prints every JSON-RPC frame: initialize, tools/list, tools/call. This
  is the best demo for learning the protocol itself.
- Read: `servers/common.py`, `servers/repo_server.py`,
  `reviewer/mcp_bridge.py` (allow-list), `reviewer/mcp_pins.py` (pinning).
- Exercise: add `"comment_on_commit"` to `ALLOW` at the top of
  `demos/ch4/d02_allow_list.py` and rerun d02. The write goes through. That is the point: the client decides, not the
  server.

**Ch5: static checker** · demos d01, d03
- Read: `reviewer/context.py` (tree-sitter context pack), `reviewer/sarif.py`.
- Exercise: compare what d01's left column (the raw diff) hides with what the
  context pack adds, for a seed of your choice.

**Ch6: observability** · nothing runs offline except tests
- Read: `reviewer/telemetry.py`, `scripts/cost_report.py`.
- Look at real recorded spans: `work/spans.jsonl` (`head -5`).
- Tests: `test_telemetry.py`, `test_cost_report.py`, `test_faults.py`
  (the mystery fault).

**Ch7: redaction and injection** · demos d01, d02
- d01 shows Presidio vs OpenMed vs secrets regex on the same diff.
- Read: `reviewer/redact.py`, `reviewer/redact_detectors.py`,
  `reviewer/injection.py`, `reviewer/render.py`.
- Exercise: in `redact_detectors.py`, raise `THRESHOLD` from 0.4 to 0.8 and
  rerun d01. Watch what leaks (it's the same lesson as "St. Anne's Hospital"
  in the OpenMed tour).

**Ch8: compliance knowledge base** · demo d02
- Read: `reviewer/kb/chunk.py`, `reviewer/kb/cite.py`, `tests/fakes.py`
  (`FakeKB`).
- Exercise: why does d02 reject the GDPR Art. 9 citation even though it is
  real? Find the line in `cite.py` that decides.

**Ch9: CI gate** · demo d01
- Read: `reviewer/ci/gate.py`, `config/gate.yaml`.
- Exercise: add `medium` to `fail_on_confirmed` in `config/gate.yaml` and
  rerun d01. Count how many rows flip to FAIL.

**OpenMed** (from `practice/`)
```bash
cd practice && .venv/bin/python openmed_01_tour.py
```
Try: change `NOTE` to your own synthetic text, set `confidence_threshold=0.5`
on `deidentify`, and check whether the hospital name still leaks.

## Optional, tonight while online (nothing below has been done)

| Step | Unlocks | Cost |
|---|---|---|
| Create `.env` from `.env.example`, then record each real-model demo: `python -m demos.ch1.d02_stateless 2>&1 \| tee practice/recordings/ch1_d02.txt` | Read real model behaviour on the plane | API tokens (d03 and ch5 d02 are the costly ones) |
| `brew install temporal` | ch3 d01 and d03, plus the Temporal web UI at localhost:8233 | Small download |
| `docker pull pgvector/pgvector:0.8.7-pg17-bookworm` | ch8 d01 and d03 | About 150 MB |
| `pip install langgraph` into `practice/.venv` | LangGraph study (needs a fake chat model offline) | Download, and not part of this course |
