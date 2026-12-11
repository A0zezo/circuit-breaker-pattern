# circuit-breaker-pattern

A circuit breaker with closed, open and half-open states, an injected clock, a trial budget for
half-open probes, and a record of every transition. The demo runs one failing dependency timeline
with a breaker and without one.

## Layout

```
breaker/circuit.py     CircuitBreaker with states, failure counting, cooldown, half-open trials
tests/test_circuit.py  8 tests: opening, blocking, reset on success, half-open success and failure
demo.py               the runs whose output is below
```

## Run it

```
pip install -r requirements.txt
python demo.py
python -m pytest -q
```

## Real output

`python demo.py`:

```
one call every 2 seconds from t=0 to t=70, dependency down from t=10 to t=40
    t      state           outcome
    0     closed                ok
   10     closed           timeout
   12     closed           timeout
   14       open           timeout
   16       open   short-circuited
   18       open   short-circuited
   20       open   short-circuited
   22       open   short-circuited
   24       open   short-circuited
   26       open   short-circuited
   28       open   short-circuited
   30       open           timeout
   32       open   short-circuited
   34       open   short-circuited
   36       open   short-circuited
   38       open   short-circuited
   40       open   short-circuited
   42       open   short-circuited
   44       open   short-circuited
   46     closed                ok

breaker stats: {'state': 'closed', 'consecutive_failures': 0, 'calls_allowed': 22, 'calls_blocked': 14, 'transitions': 5}
service attempts: 22, service failures: 4

same timeline without a breaker: 36 attempts, 15 failures (14 more calls into a dead dependency)

state transitions recorded by the breaker:
  t= 14.0  closed -> open
  t= 30.0  open -> half_open
  t= 30.0  half_open -> open
  t= 46.0  open -> half_open
  t= 46.0  half_open -> closed
```

`python -m pytest -q`:

```
8 passed in 0.01s
```

## What the numbers say

- Over a 70-second timeline with a call every 2 seconds and the dependency down from t=10 to t=40,
  the breaker opened at t=14 after three consecutive failures and blocked 14 calls. The service saw
  22 attempts instead of 36 and 4 failures instead of 15.
- The half-open probe is the interesting part: at t=30 the cooldown expired, the trial call failed
  because the dependency was still down, and the breaker reopened immediately and waited another
  15 seconds. At t=46 the probe succeeded and the circuit closed.
- Five transitions in total, each recorded with its timestamp, which is what you need to explain a
  latency graph after an incident.

## Limits

- In-process only. A breaker per process means N processes each discovering the outage on their own;
  a shared breaker needs shared state.
- No failure classification: every exception counts the same, so a 404 and a timeout are treated
  alike. Real use usually counts only the errors that mean "dependency is unhealthy".
- No rolling window, no exponential backoff on the cooldown, no jitter, no metrics export.
- Not thread-safe beyond simple attribute updates; the counters are Python ints and the state
  transitions assume one caller at a time.
