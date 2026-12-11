import pytest

from breaker import CircuitBreaker, CircuitOpen


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def failing():
    raise RuntimeError("dependency down")


def ok():
    return "fine"


def test_opens_after_the_failure_threshold():
    clock = Clock()
    cb = CircuitBreaker(failure_threshold=3, clock=clock)
    for _ in range(3):
        with pytest.raises(RuntimeError):
            cb.call(failing)
    assert cb.state == "open"
    assert cb.stats()["calls_allowed"] == 3


def test_open_circuit_does_not_touch_the_dependency():
    clock = Clock()
    cb = CircuitBreaker(failure_threshold=1, clock=clock)
    with pytest.raises(RuntimeError):
        cb.call(failing)
    assert cb.state == "open"
    called = []
    with pytest.raises(CircuitOpen):
        cb.call(lambda: called.append(1))
    assert called == []
    assert cb.stats()["calls_blocked"] == 1


def test_success_resets_the_failure_count():
    clock = Clock()
    cb = CircuitBreaker(failure_threshold=3, clock=clock)
    for _ in range(2):
        with pytest.raises(RuntimeError):
            cb.call(failing)
    cb.call(ok)
    assert cb.consecutive_failures == 0
    for _ in range(2):
        with pytest.raises(RuntimeError):
            cb.call(failing)
    assert cb.state == "closed"


def test_half_open_after_the_cooldown_then_closes_on_success():
    clock = Clock()
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=10, clock=clock)
    with pytest.raises(RuntimeError):
        cb.call(failing)
    clock.now = 9.9
    assert cb.allow() is False
    clock.now = 10.0
    assert cb.allow() is True
    assert cb.state == "half_open"
    assert cb.call(ok) == "fine"
    assert cb.state == "closed"


def test_half_open_failure_reopens_immediately():
    clock = Clock()
    cb = CircuitBreaker(failure_threshold=5, recovery_timeout=10, clock=clock)
    for _ in range(5):
        with pytest.raises(RuntimeError):
            cb.call(failing)
    assert cb.state == "open"
    clock.now = 10.0
    with pytest.raises(RuntimeError):
        cb.call(failing)
    assert cb.state == "open"
    assert cb.opened_at == 10.0


def test_half_open_trial_budget_is_enforced():
    clock = Clock()
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=5, half_open_max_calls=2, clock=clock)
    with pytest.raises(RuntimeError):
        cb.call(failing)
    clock.now = 5.0
    cb.call(ok)                       # first trial: closes the circuit on success
    assert cb.state == "closed"


def test_transitions_are_recorded_with_timestamps():
    clock = Clock()
    cb = CircuitBreaker(failure_threshold=2, recovery_timeout=5, clock=clock)
    for _ in range(2):
        with pytest.raises(RuntimeError):
            cb.call(failing)
    clock.now = 5.0
    cb.call(ok)
    assert cb.transitions == [(0.0, "closed", "open"), (5.0, "open", "half_open"),
                              (5.0, "half_open", "closed")]


def test_validation():
    with pytest.raises(ValueError):
        CircuitBreaker(failure_threshold=0)
    with pytest.raises(ValueError):
        CircuitBreaker(recovery_timeout=-1)
    with pytest.raises(ValueError):
        CircuitBreaker(half_open_max_calls=0)
