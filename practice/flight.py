"""Walk through every offline demo, one at a time, with no network.

Run from the repo root with the course venv:

    .venv/bin/python practice/flight.py          # all chapters
    .venv/bin/python practice/flight.py ch3 ch4  # just these

For each demo it prints the "Watch for" part of its docstring, runs it, then
waits for Enter so you can read the output before moving on. Type s to skip
a demo or q to quit.
"""

import ast
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Only demos verified to run with no network and no API key (14 Dec 2026).
OFFLINE = [
    "ch1.d04_stop_reasons", "ch1.d05_repair", "ch1.d06_path_guard",
    "ch2.d03_handoff_loss",
    "ch3.d02_nondeterminism",
    "ch4.d01_hello_mcp", "ch4.d02_allow_list", "ch4.d03_tool_poisoning",
    "ch5.d01_ast_context", "ch5.d03_sarif",
    "ch7.d01_redaction", "ch7.d02_markdown_exfil",
    "ch8.d02_citation_check",
    "ch9.d01_gate_matrix",
]

# Belt and braces: make any accidental download fail fast instead of hanging,
# and make sure nothing reaches for a real model.
ENV = {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "ANTHROPIC_API_KEY": ""}


def docstring(module: str) -> str:
    path = ROOT / "demos" / (module.replace(".", "/") + ".py")
    return ast.get_docstring(ast.parse(path.read_text())) or ""


def ask(prompt: str) -> str:
    """Pause for the reader; with no keyboard (piped, or a chat command box) just carry on."""
    if not sys.stdin.isatty():
        print(prompt)
        return ""
    return input(prompt).strip().lower()


def main(chapters: list[str]) -> None:
    demos = [m for m in OFFLINE if not chapters or m.split(".")[0] in chapters]
    for i, module in enumerate(demos, 1):
        doc = docstring(module)
        print("\n" + "=" * 78 + f"\n[{i}/{len(demos)}] {module}\n" + "=" * 78)
        print(doc.split("\n\n")[0])  # the one-line topic
        if "Watch for" in doc:
            print("\nWATCH FOR" + doc.split("Watch for", 1)[1])
        answer = ask("\nEnter to run, s to skip, q to quit: ")
        if answer == "q":
            return
        if answer == "s":
            continue
        subprocess.run([sys.executable, "-m", f"demos.{module}"], cwd=ROOT, env=ENV)
        ask("\n-- done. Enter for the next demo --")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.")
