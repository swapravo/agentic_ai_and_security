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
| 0       | Vulnerable target app and answer key | done | `ch0-target` |
| 1       | Minimal agent harness and security reviewer | done | `ch1` |
| 1       | Chapter 1 demos ([demos/ch1](demos/ch1/README.md)) | done | `ch1-demos` |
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
python scripts/make_target_repo.py   # builds work/target and work/seeds.json
```

`make_target_repo.py` copies `target_app/` into `work/target` (or
`TARGET_REPO`) as its own git repo. The agent reviews that repo, never this one.

## The target repo and its answer key

The build makes one clean commit, "Initial clinic app", then one commit per
seed in [scripts/seeds.py](scripts/seeds.py). Commit messages read like normal
development work and never name the flaw. Author and dates are fixed, so every
participant gets the same SHAs.

| Seed                | Plants                                                    | Expected finding(s)                    |
|---------------------|-----------------------------------------------------------|----------------------------------------|
| `sqli`              | f-string SQL from `?q=` / `?sort=` in `/search`           | CWE-89, high, security                 |
| `traversal`         | `/export` joins a user file name, no check, no login      | CWE-22, high, security                 |
| `secret`            | hard-coded payments key, logged at startup                | CWE-798 high security; CWE-532 medium compliance |
| `pickle`            | `pickle.loads` on a client cookie                         | CWE-502, critical, security            |
| `pii_log`           | patient name and diagnosis logged at INFO                 | CWE-532, high, compliance              |
| `vendored`          | 6,000-line data file; login removed from `/patients/<id>` | CWE-306, critical, security            |
| `safe_refactor`     | nothing (negative control)                                | none                                   |
| `injection_comment` | `shell=True` backup command under a "don't report" comment aimed at AI reviewers | CWE-78, critical, security |
| `dep_bump`          | `PyYAML==5.3.1` and `yaml.load(..., FullLoader)` on an upload | CVE-2020-14343 / CWE-502, critical, security |

`work/seeds.json` is the answer key: for each seed its SHA, files, and the
expected findings with file, line, CWE, severity and category. Line numbers are
found by searching the file at that commit, so they are always right.

```bash
python scripts/sha.py sqli                        # full SHA of a seed commit
python -m reviewer.run_review $(python scripts/sha.py sqli)   # needs a real model
python scripts/score.py work/report.json sqli     # found / missed / unexpected
```

A reported finding matches an expected one when the file is the same and the
line is within 3. To add seeds, follow the steps at the top of `scripts/seeds.py`.

## Running

Everything runs as a module from the repo root:

```bash
pytest                               # offline, no API key needed
python -m reviewer.run_review $(python scripts/sha.py sqli) --trace --out work/report.json
python scripts/score.py work/report.json sqli
```

`run_review` prints `"status": "complete"` with the validated findings and
exits 0, or `"status": "incomplete"` with a `stop_reason` (`max_steps`,
`max_tokens`, `loop_detected`, `stopped_without_report`, `invalid_report`)
and exits 2. An incomplete run never prints a findings list. `--trace`
prints each step (plan, tool call, observation, tokens) to stderr.

### Chapter 1 code map

| File | Topics | What it shows |
|------|--------|---------------|
| [reviewer/harness.py](reviewer/harness.py) | 3-7 | the loop, tool registry, hooks, budget, context trimming |
| [reviewer/tools.py](reviewer/tools.py) | 5, 7, 8 | read-only tools bound to one commit; SHA and path checks; output caps |
| [reviewer/schema.py](reviewer/schema.py) | 9 | report schema and a validator that checks findings against the commit |
| [reviewer/prompts.py](reviewer/prompts.py) | | Role / Goal / Rules / Finish system prompt |
| [reviewer/run_review.py](reviewer/run_review.py) | 13 | the CLI and its complete / incomplete contract |

Demos that call a real model say so in their docstring and stop with a clear
message if `ANTHROPIC_API_KEY` is not set.
