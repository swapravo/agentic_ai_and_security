"""Chapter 0 (course setup): the single doorway to the model.

Every model call in the course goes through this module. Keeping client
creation and model selection in one place means:

- tests can swap in a fake client (set_client) and run offline;
- Chapter 3 can turn off SDK retries (max_retries=0) so Temporal owns them;
- no model name is ever hard-coded; each role reads it from the environment.
"""

from __future__ import annotations

import os
import sys
from typing import Any

from dotenv import load_dotenv

# Load .env once, at import. Real environment variables win over .env values,
# so CI or a shell export can always override the file.
load_dotenv()

# Each role the agent plays maps to the environment variable naming its model.
# Different roles can use different models (e.g. a cheaper planner).
ROLE_ENV_VARS = {
    "review": "REVIEW_MODEL",
    "planner": "PLANNER_MODEL",
    "verifier": "VERIFIER_MODEL",
}

# Test hook: when set, get_client() returns this instead of a real client.
_override_client: Any | None = None


def set_client(client: Any) -> None:
    """Make get_client() return `client` (used by tests with FakeClient)."""
    global _override_client
    _override_client = client


def reset_client() -> None:
    """Undo set_client() so get_client() builds real clients again."""
    global _override_client
    _override_client = None


def get_client(max_retries: int | None = None) -> Any:
    """Return an Anthropic client, or the test override if one is set.

    max_retries=None keeps the SDK's own default. Chapter 3 passes 0 because
    retrying in two layers (SDK and Temporal) multiplies attempts and hides
    failures from the workflow history.
    """
    if _override_client is not None:
        return _override_client

    # Imported here, not at module top, so tests never need the real SDK
    # to construct anything.
    import anthropic

    if max_retries is None:
        return anthropic.Anthropic()
    return anthropic.Anthropic(max_retries=max_retries)


def model(role: str) -> str:
    """Return the model name for `role` ("review", "planner" or "verifier")."""
    if role not in ROLE_ENV_VARS:
        known = ", ".join(sorted(ROLE_ENV_VARS))
        raise ValueError(f"Unknown model role {role!r}; expected one of: {known}")

    var = ROLE_ENV_VARS[role]
    value = os.environ.get(var, "").strip()
    if not value:
        raise RuntimeError(
            f"Environment variable {var} is not set. "
            f"Set it in .env (see .env.example) to choose the {role} model."
        )
    return value


def require_api_key() -> None:
    """Exit with a clear message if ANTHROPIC_API_KEY is missing.

    Demos that call a real model call this first, so a missing key fails
    before any work starts instead of deep inside an SDK stack trace.
    """
    if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
        sys.exit(
            "This demo calls a real model and needs ANTHROPIC_API_KEY.\n"
            "Copy .env.example to .env and fill in your key, then try again."
        )
