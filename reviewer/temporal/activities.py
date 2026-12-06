"""Chapter 3, Topics 27, 29 and 30: the review's steps as Temporal activities.

Activities are where the non-deterministic work lives: model calls, git, the
clock. Temporal records each activity's result in the workflow history, so
after a crash a finished activity is never run (or paid for) again.
"""

from __future__ import annotations

import contextlib
import contextvars
import os
import threading
from dataclasses import dataclass
from typing import Callable

import anthropic
from temporalio import activity
from temporalio.exceptions import ApplicationError

from reviewer import llm
from reviewer.planner import plan_review
from reviewer.review import finish_review
from reviewer.specialists import run_specialist

KEEP_ALIVE_SECONDS = 10


@dataclass
class ReviewRequest:
    commit: str
    approval_timeout_seconds: float = 24 * 60 * 60


@dataclass
class SpecialistTask:
    name: str
    commit: str
    brief: str


@dataclass
class VerifyTask:
    commit: str
    plan: dict
    results: list[dict]


@dataclass
class Approval:
    decision: str  # "block" | "accept_risk"
    by: str
    note: str = ""


class SimulatedRateLimit(Exception):
    """LAB AID ONLY. FAKE_RATE_LIMITS=N makes specialist_activity fail its first
    N attempts with this (retryable) error, so the lab can watch Temporal retry
    without waiting for a real 429. Never set it outside the lab."""


def _call(fn: Callable, *args, **kwargs):
    # Topic 29: with SDK retries on, a 429 would be retried inside the
    # activity AND by Temporal, multiplying attempts and hiding them from the
    # history. max_retries=0 for every client created in this process.
    llm.set_default_max_retries(0)
    try:
        return fn(*args, **kwargs)
    except (anthropic.AuthenticationError, anthropic.BadRequestError) as exc:
        # Topic 30: retrying cannot fix a bad key or a malformed request.
        raise ApplicationError(str(exc), type=type(exc).__name__, non_retryable=True) from exc


@contextlib.contextmanager
def keep_alive(last_step: list[int]):
    """Heartbeat every few seconds even during one long model call.

    on_step heartbeats only after a call returns; a single slow call could
    outlast the 30s heartbeat timeout. This ticker dies with the worker, so a
    crashed worker is still noticed within the timeout.
    """
    stop = threading.Event()

    def tick() -> None:
        while not stop.wait(KEEP_ALIVE_SECONDS):
            activity.heartbeat(last_step[0])

    thread = threading.Thread(target=contextvars.copy_context().run, args=(tick,), daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()


@activity.defn
def plan_activity(request: ReviewRequest) -> dict:
    return _call(plan_review, request.commit)


@activity.defn
def specialist_activity(task: SpecialistTask) -> dict:
    attempt = activity.info().attempt
    fake_limits = int(os.environ.get("FAKE_RATE_LIMITS") or 0)
    activity.logger.info(f"specialist {task.name}: attempt {attempt}")
    if attempt <= fake_limits:
        raise SimulatedRateLimit(f"LAB AID: simulated rate limit on attempt {attempt} "
                                 f"(FAKE_RATE_LIMITS={fake_limits})")
    last_step = [0]

    def on_step(step) -> None:
        last_step[0] = step.n
        activity.heartbeat(step.n)  # Topic 27: "still alive, at step n"

    with keep_alive(last_step):
        return _call(run_specialist, task.name, task.commit, task.brief, on_step)


@activity.defn
def verify_and_merge_activity(task: VerifyTask) -> dict:
    return _call(finish_review, task.commit, task.plan, task.results)
