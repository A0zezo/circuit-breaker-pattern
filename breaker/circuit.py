"""A circuit breaker: stop calling a failing dependency, then probe it carefully.

States:
  closed    - calls pass through; consecutive failures are counted
  open      - calls raise CircuitOpen without touching the dependency
  half_open - after the cooldown, a limited number of trial calls are allowed;
              one success closes the circuit, one failure reopens it

The clock is injected so the state machine can be tested without sleeping.
"""
from __future__ import annotations

import time


class CircuitOpen(RuntimeError):
    """Raised instead of calling the dependency while the circuit is open."""


class CircuitBreaker:
    def __init__(self, failure_threshold: int = 5, recovery_timeout: float = 30.0,
                 half_open_max_calls: int = 1, clock=time.monotonic, name: str = "breaker"):
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be at least 1")
        if recovery_timeout < 0:
            raise ValueError("recovery_timeout must be non-negative")
        if half_open_max_calls < 1:
            raise ValueError("half_open_max_calls must be at least 1")
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        self.clock = clock
        self.name = name
        self.state = "closed"
        self.consecutive_failures = 0
        self.opened_at = None
        self.half_open_calls = 0
        self.calls_allowed = 0
        self.calls_blocked = 0
        self.transitions: list[tuple[float, str, str]] = []

    # ---------- state handling ----------
    def _transition(self, new_state: str):
        if new_state != self.state:
            self.transitions.append((self.clock(), self.state, new_state))
            self.state = new_state

    def _maybe_half_open(self):
        if self.state == "open" and self.clock() - self.opened_at >= self.recovery_timeout:
            self.half_open_calls = 0
            self._transition("half_open")

    @property
    def is_closed(self) -> bool:
        return self.state == "closed"

    def allow(self) -> bool:
        """Whether a call would be attempted right now. Does not change state."""
        self._maybe_half_open()
        if self.state == "closed":
            return True
        if self.state == "open":
            return False
        return self.half_open_calls < self.half_open_max_calls

    # ---------- the call ----------
    def call(self, fn, *args, **kwargs):
        self._maybe_half_open()
        if self.state == "open":
            self.calls_blocked += 1
            raise CircuitOpen(f"{self.name} is open, call rejected")
        if self.state == "half_open":
            if self.half_open_calls >= self.half_open_max_calls:
                self.calls_blocked += 1
                raise CircuitOpen(f"{self.name} is half-open, trial budget used")
            self.half_open_calls += 1
        self.calls_allowed += 1
        try:
            result = fn(*args, **kwargs)
        except Exception:
            self._on_failure()
            raise
        self._on_success()
        return result

    def _on_success(self):
        self.consecutive_failures = 0
        if self.state == "half_open":
            self._transition("closed")

    def _on_failure(self):
        self.consecutive_failures += 1
        if self.state == "half_open":
            self.opened_at = self.clock()
            self._transition("open")
            return
        if self.consecutive_failures >= self.failure_threshold:
            self.opened_at = self.clock()
            self._transition("open")

    # ---------- introspection ----------
    def stats(self) -> dict:
        return {
            "state": self.state,
            "consecutive_failures": self.consecutive_failures,
            "calls_allowed": self.calls_allowed,
            "calls_blocked": self.calls_blocked,
            "transitions": len(self.transitions),
        }

    def __repr__(self):
        return f"CircuitBreaker(name={self.name!r}, state={self.state!r})"
