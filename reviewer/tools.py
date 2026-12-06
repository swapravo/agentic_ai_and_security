"""Chapter 1, Topics 5, 7 and 8: read-only review tools bound to one commit.

Every read comes from git objects at the reviewed commit (git show <sha>:path,
git grep <sha>), never from the working tree. No checkout is needed, and the
evidence the model quotes always matches the version under review.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Callable

from dotenv import load_dotenv

from reviewer.harness import Tool

REPO_ROOT = Path(__file__).resolve().parents[1]
COMMIT_RE = re.compile(r"^[0-9a-f]{7,40}$")
GIT_TIMEOUT = 20
MAX_CHARS = 6000
MAX_LINES = 200

# Topic 8: Chapter 2's --break demo sets this to False to show what happens
# when a 6,000-line file goes straight into the context.
CAPS_ENABLED = True

POLICY_PATH = REPO_ROOT / "policies" / "policy.md"
# Chapter 2's --break loop: a miss returns only "not found", with no list of
# valid IDs, so the model has nothing to correct itself with and keeps guessing.
POLICY_BARE_MISS = False


def target_repo() -> Path:
    load_dotenv(REPO_ROOT / ".env")
    path = Path(os.environ.get("TARGET_REPO") or "work/target").expanduser()
    return path if path.is_absolute() else REPO_ROOT / path


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    # Topic 7: a list of arguments and no shell, so nothing is ever parsed
    # by a shell; a timeout, so a stuck git cannot hang the agent.
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                          text=True, timeout=GIT_TIMEOUT, check=False)


def check_commit(commit: str) -> str:
    # Topic 7: git reads "--output=x" as an option, not a revision, and that
    # one writes a file. Only plain hex SHAs reach git.
    if not isinstance(commit, str) or not COMMIT_RE.match(commit):
        raise ValueError(f"Not a commit SHA (7-40 lowercase hex characters): {commit!r}")
    return commit


def resolve_commit(commit: str, repo: Path) -> str:
    result = git(repo, "rev-parse", "--verify", "--quiet", f"{check_commit(commit)}^{{commit}}")
    if result.returncode != 0:
        raise ValueError(f"Commit {commit} not found in {repo}")
    return result.stdout.strip()


def safe_path(path: str, root: Path | None = None) -> str:
    """Return `path` relative to the repo root, or raise PermissionError."""
    root = (root or target_repo()).resolve()
    if not path or Path(path).is_absolute():
        raise PermissionError(f"Only relative paths inside the repo are allowed: {path!r}")
    full = (root / path).resolve()
    if not full.is_relative_to(root):
        raise PermissionError(f"Path escapes the repository: {path!r}")
    return full.relative_to(root).as_posix()


def cap(text: str, max_chars: int = MAX_CHARS, enabled: bool | None = None) -> str:
    # Topic 8: never truncate silently. The note tells the model that it is
    # missing something and how to ask for it.
    if enabled is None:
        enabled = CAPS_ENABLED
    if not enabled or len(text) <= max_chars:
        return text
    cut = len(text) - max_chars
    return (text[:max_chars] + f"\n[truncated: {cut} of {len(text)} characters cut. Ask for a "
            "narrower range: read_file with start_line/end_line, or a more specific search_code pattern.]")


def make_reader(commit: str, repo: Path | None = None) -> Callable[[str], str | None]:
    """read_at_commit(path) -> file text at the commit, or None if missing/unsafe."""
    repo = Path(repo) if repo else target_repo()
    sha = resolve_commit(commit, repo)

    def read_at_commit(path: str) -> str | None:
        try:
            rel = safe_path(path, repo)
        except PermissionError:
            return None
        result = git(repo, "show", f"{sha}:{rel}")
        return result.stdout if result.returncode == 0 else None

    return read_at_commit


def make_tools(commit: str, repo: Path | None = None, caps: bool | None = None) -> list[Tool]:
    """The reviewer's three tools, all bound to one commit."""
    repo = Path(repo) if repo else target_repo()
    sha = resolve_commit(commit, repo)

    def get_diff() -> str:
        result = git(repo, "show", "--no-color", "--no-ext-diff", "--format=%H%n%s", sha)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        return cap(result.stdout, enabled=caps)

    def read_file(path: str, start_line: int = 1, end_line: int = MAX_LINES) -> str:
        rel = safe_path(path, repo)
        result = git(repo, "show", f"{sha}:{rel}")
        if result.returncode != 0:
            raise FileNotFoundError(f"{rel} does not exist at commit {sha[:7]}")
        lines = result.stdout.splitlines()
        start, end = int(start_line), int(end_line)
        if start < 1 or end < start:
            raise ValueError("Need 1 <= start_line <= end_line")
        if start > len(lines):
            return f"{rel} has only {len(lines)} lines"
        end = min(end, start + MAX_LINES - 1, len(lines))
        body = "\n".join(f"{n:>4}  {lines[n - 1]}" for n in range(start, end + 1))
        more = f"\n[{len(lines) - end} more lines: call read_file with start_line={end + 1}]" \
            if end < len(lines) else ""
        return cap(f"{rel} lines {start}-{end} of {len(lines)}\n{body}{more}", enabled=caps)

    def search_code(pattern: str) -> str:
        if not pattern:
            raise ValueError("pattern must not be empty")
        # "-e" marks the pattern as a pattern even if it starts with "-".
        result = git(repo, "grep", "-n", "-I", "-e", pattern, sha, "--")
        if result.returncode == 1:
            return f"No matches for {pattern!r} at {sha[:7]}"
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip())
        lines = [line.removeprefix(f"{sha}:") for line in result.stdout.splitlines()]
        return cap("\n".join(lines), enabled=caps)

    return [
        Tool("get_diff", "Show the reviewed commit: its SHA, subject line and full diff. "
             "Start here.", {"type": "object", "properties": {}}, get_diff),
        Tool("read_file", f"Read a file as it is at the reviewed commit, with line numbers. "
             f"At most {MAX_LINES} lines per call; use start_line/end_line for more.",
             {"type": "object", "properties": {
                 "path": {"type": "string", "description": "Path relative to the repo root"},
                 "start_line": {"type": "integer", "minimum": 1},
                 "end_line": {"type": "integer", "minimum": 1}},
              "required": ["path"]}, read_file),
        Tool("search_code", "Search all files at the reviewed commit (git grep, basic regex). "
             "Returns file:line:text.",
             {"type": "object", "properties": {"pattern": {"type": "string"}},
              "required": ["pattern"]}, search_code),
    ]


def policy_sections(path: Path = POLICY_PATH) -> dict[str, str]:
    """{"LOG-1": "## LOG-1: ...text...", ...} from the "## ID: title" headings."""
    sections: dict[str, str] = {}
    current = None
    for line in path.read_text().splitlines():
        match = re.match(r"^## ([A-Z]+-\d+)\b", line)
        if match:
            current = match.group(1)
            sections[current] = ""
        if current:
            sections[current] += line + "\n"
    return {key: text.strip() for key, text in sections.items()}


def get_policy(section: str, bare_miss: bool | None = None) -> str:
    sections = policy_sections()
    key = str(section).strip().upper()
    if key in sections:
        return sections[key]
    if POLICY_BARE_MISS if bare_miss is None else bare_miss:
        return "not found"
    # A useful miss names the valid choices, so the next call can be right.
    return f"No policy section {section!r}. Valid section IDs: {', '.join(sections)}"


def make_policy_tool(bare_miss: bool | None = None) -> Tool:
    return Tool("get_policy", "Return the text of one section of the data-handling policy, by "
                "section ID (for example LOG-1). Cite the ID in compliance findings.",
                {"type": "object", "properties": {"section": {"type": "string"}},
                 "required": ["section"]},
                lambda section: get_policy(section, bare_miss))
