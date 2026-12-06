# Security & Compliance Review Agent

> [!WARNING]
> **`target_app/` IS INTENTIONALLY VULNERABLE.** It exists only so the agent
> has real flaws to find. **Never deploy it, never expose it to a network, and
> never bind it to anything other than `127.0.0.1`.** Do not reuse its code.

Reference code for a 16-hour course in which participants build an AI
code-review agent for security and compliance, step by step, across nine
chapters. The repo holds:

- `reviewer/`: the reference implementation of the agent
- `servers/`: MCP servers the agent talks to
- `demos/chN/`: small runnable demos, one folder per chapter
- `target_app/`: a deliberately vulnerable sample app the agent reviews
- `tests/`: offline tests that run with no API key

No agent frameworks are used. Every moving part (the loop, the tools, the
state, the retries) is plain Python you can read. Conventions are in
[CLAUDE.md](CLAUDE.md).

## Chapters

| Chapter | Topic                | Status  | Tag   |
|---------|----------------------|---------|-------|
| 0       | Repository skeleton  | done    | `ch0` |
| 1       | TBD                  | planned |       |
| 2       | TBD                  | planned |       |
| 3       | TBD                  | planned |       |
| 4       | TBD                  | planned |       |
| 5       | TBD                  | planned |       |
| 6       | TBD                  | planned |       |
| 7       | TBD                  | planned |       |
| 8       | TBD                  | planned |       |
| 9       | TBD                  | planned |       |

Check out a chapter's finished state with `git checkout chN`.

## Setup

Requires Python 3.11 or newer.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then fill in your key and model names
python scripts/make_target_repo.py   # added in a later chapter; skip until it exists
```

`make_target_repo.py` copies `target_app/` into `work/target` (or
`TARGET_REPO`) as its own git repo. The agent reviews that repo, never this one.

## Running

Everything runs as a module from the repo root:

```bash
pytest                               # offline, no API key needed
python -m demos.ch1.d02_stateless    # example demo (arrives in Chapter 1)
```

Demos that call a real model say so in their docstring and stop with a clear
message if `ANTHROPIC_API_KEY` is not set.
