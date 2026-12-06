"""Chapter 1, Topic 9: the report schema and a validator that checks meaning.

Pydantic checks the shape (types, enums, ranges). That is not enough: a
well-formed finding can still point at a file that does not exist or quote
code nobody wrote. The validator checks every finding against the commit.
"""

from __future__ import annotations

from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str = Field(description="Path relative to the repo root, e.g. app.py")
    line: int = Field(ge=1, description="Line number in the file at the reviewed commit, "
                                        "as read_file shows it (not a position in the diff)")
    severity: Literal["critical", "high", "medium", "low", "info"]
    category: Literal["security", "compliance"]
    title: str = Field(max_length=120)
    evidence: str = Field(min_length=1, description="Code copied exactly from the file, "
                                                    "without line numbers or diff +/- markers")
    recommendation: str
    confidence: float = Field(ge=0, le=1)
    cwe: str | None = Field(default=None, description='For example "CWE-89"')


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid")

    commit: str
    summary: str
    findings: list[Finding]


def _inline_refs(node: Any, defs: dict) -> Any:
    # Pydantic puts Finding under $defs and points at it with $ref. Inlining
    # gives the model (and any strict schema checker) one self-contained schema.
    if isinstance(node, dict):
        if "$ref" in node:
            return _inline_refs(defs[node["$ref"].split("/")[-1]], defs)
        return {key: _inline_refs(value, defs) for key, value in node.items() if key != "$defs"}
    if isinstance(node, list):
        return [_inline_refs(item, defs) for item in node]
    return node


def report_schema() -> dict:
    schema = Report.model_json_schema()
    return _inline_refs(schema, schema.get("$defs", {}))


SUBMIT_SPEC = {
    "name": "submit_report",
    "description": "Submit the final review. Call exactly once, at the end, with every finding.",
    "input_schema": report_schema(),
}


def _field(loc: tuple) -> str:
    """("findings", 2, "severity") -> "findings[2].severity"."""
    path = ""
    for part in loc:
        path += f"[{part}]" if isinstance(part, int) else (f".{part}" if path else str(part))
    return path or "report"


def _normalise(text: str) -> str:
    return " ".join(text.split())


def make_validator(read_at_commit: Callable[[str], str | None]):
    """Return validate(data) -> (ok, message). Messages name the exact field."""

    def validate(data: Any) -> tuple[bool, str]:
        try:
            report = Report.model_validate(data)
        except ValidationError as exc:
            return False, "; ".join(f"{_field(e['loc'])}: {e['msg']}" for e in exc.errors())

        # Report every problem at once: the model gets only one repair attempt.
        problems = []
        for i, finding in enumerate(report.findings):
            text = read_at_commit(finding.file)
            if text is None:
                problems.append(f"findings[{i}].file: {finding.file} does not exist at the reviewed commit")
                continue
            total = len(text.splitlines())
            if finding.line > total:
                problems.append(f"findings[{i}].line: {finding.line} is past the end of "
                                f"{finding.file} ({total} lines)")
            if _normalise(finding.evidence) not in _normalise(text):
                problems.append(f"findings[{i}].evidence does not appear in {finding.file}")
        return (False, "; ".join(problems)) if problems else (True, "ok")

    return validate
