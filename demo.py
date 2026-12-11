"""A dependency that fails for a while: with a breaker and without one."""
from breaker import CircuitBreaker, CircuitOpen


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class Service:
    """Fails between down_from and down_until, succeeds otherwise."""

    def __init__(self, down_from, down_until):
        self.down_from = down_from
        self.down_until = down_until
        self.attempts = 0
        self.failures = 0

    def __call__(self, t):
        self.attempts += 1
        if self.down_from <= t < self.down_until:
            self.failures += 1
            raise TimeoutError("dependency timed out")
        return "ok"


clock = Clock()
service = Service(down_from=10.0, down_until=40.0)
breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=15.0, clock=clock, name="payments")

print("one call every 2 seconds from t=0 to t=70, dependency down from t=10 to t=40")
print(f"{'t':>5}{'state':>11}{'outcome':>18}")
last_state = None
for step in range(36):
    clock.now = step * 2.0
    try:
        breaker.call(service, clock.now)
        outcome = "ok"
    except CircuitOpen:
        outcome = "short-circuited"
    except TimeoutError:
        outcome = "timeout"
    if breaker.state != last_state or outcome != "ok":
        print(f"{clock.now:>5.0f}{breaker.state:>11}{outcome:>18}")
    last_state = breaker.state

print()
print("breaker stats:", breaker.stats())
print(f"service attempts: {service.attempts}, service failures: {service.failures}")
print()
no_breaker = Service(down_from=10.0, down_until=40.0)
for step in range(36):
    try:
        no_breaker(step * 2.0)
    except TimeoutError:
        pass
print(f"same timeline without a breaker: {no_breaker.attempts} attempts, {no_breaker.failures} failures "
      f"({no_breaker.attempts - service.attempts} more calls into a dead dependency)")
print()
print("state transitions recorded by the breaker:")
for when, old, new in breaker.transitions:
    print(f"  t={when:>5.1f}  {old} -> {new}")
