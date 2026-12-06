"""Chapters 0-2 (test setup): shared fixtures.

The target repo is built once per test session in a temp dir, so tests never
touch work/ and always see the seeds as they are in this checkout.
"""

import json

import pytest

from reviewer import llm
from scripts import make_target_repo


@pytest.fixture(scope="session")
def target_build(tmp_path_factory):
    root = tmp_path_factory.mktemp("build")
    result = make_target_repo.build(root / "target", root / "seeds.json")
    result["key"] = json.loads((root / "seeds.json").read_text())
    result["by_id"] = {entry["id"]: entry for entry in result["key"]}
    return result


@pytest.fixture
def fake_model(monkeypatch):
    """Install a FakeClient: call fake_model(script) inside a test."""
    from tests.fakes import FakeClient

    for var in ("REVIEW_MODEL", "PLANNER_MODEL", "VERIFIER_MODEL"):
        monkeypatch.setenv(var, f"fake-{var.split('_')[0].lower()}-model")

    def install(script, **kwargs):
        client = FakeClient(script, **kwargs)
        llm.set_client(client)
        return client

    yield install
    llm.reset_client()
