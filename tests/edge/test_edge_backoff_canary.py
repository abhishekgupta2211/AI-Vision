"""Full-jitter backoff bounds and the canary rule."""
from __future__ import annotations

import random

import pytest

from aivision_edge.backoff import REFUSAL, TRANSPORT, Backoff
from aivision_edge.canary import NO_ANSWER, REFUSED, CanaryBlocked, CanaryGuard, StoredCredentialRefused


def test_transport_backoff_full_jitter_capped_at_8s():
    b = Backoff(rng=random.Random(1))
    delays = [b.next_delay(TRANSPORT) for _ in range(200)]
    assert all(0.0 <= d <= 8.0 for d in delays)
    assert max(delays) > 6.0  # the cap is actually reached once the exponent saturates
    assert b.ceiling(TRANSPORT) == 8.0
    # the first delays grow from a small ceiling: 0.5, 1, 2, 4, 8
    b2 = Backoff(rng=random.Random(2))
    ceilings = []
    for _ in range(6):
        ceilings.append(b2.ceiling(TRANSPORT))
        b2.next_delay(TRANSPORT)
    assert ceilings == [0.5, 1.0, 2.0, 4.0, 8.0, 8.0]


def test_refusal_backoff_capped_at_60s_and_retry_after_bounded():
    b = Backoff(rng=random.Random(3))
    delays = [b.next_delay(REFUSAL) for _ in range(200)]
    assert all(0.0 <= d <= 60.0 for d in delays) and max(delays) > 45.0
    b.reset()
    assert b.next_delay(REFUSAL, retry_after=600) == 60.0  # Retry-After honoured, never beyond the cap
    assert 30.0 <= b.next_delay(REFUSAL, retry_after=30) <= 60.0
    assert b.next_delay(TRANSPORT, retry_after=600) == 8.0


def test_reset_and_separate_counters():
    b = Backoff(rng=random.Random(4))
    for _ in range(10):
        b.next_delay(TRANSPORT)
    assert b.ceiling(TRANSPORT) == 8.0 and b.ceiling(REFUSAL) == 2.0
    b.reset()
    assert b.ceiling(TRANSPORT) == 0.5
    with pytest.raises(ValueError):
        b.next_delay("other")


class Clock:
    def __init__(self) -> None:
        self.t = 1_000_000.0

    def __call__(self) -> float:
        return self.t


def test_canary_blocks_for_300s_after_a_failure_and_persists(tmp_path):
    clock = Clock()
    g = CanaryGuard(tmp_path / "canary.json", clock=clock)
    key = "192.168.1.64:554"
    g.begin_attempt(key)
    g.record_failure(key)
    with pytest.raises(CanaryBlocked) as e:
        g.begin_attempt(key)
    assert e.value.wait_s == 300
    clock.t += 299
    with pytest.raises(CanaryBlocked):
        CanaryGuard(tmp_path / "canary.json", clock=clock).begin_attempt(key)  # survives a restart
    assert g.blocked_until("10.0.0.1:554") is None  # other recorders are unaffected
    clock.t += 1.5
    g.begin_attempt(key)  # window over: one new attempt allowed
    g.record_success(key)
    g.begin_attempt(key)
    g.record_success(key)
    st = g.state(key)
    assert st.attempts == 3 and st.failures == 1


def test_canary_reservation_prevents_parallel_unproven_attempts(tmp_path):
    clock = Clock()
    a = CanaryGuard(tmp_path / "canary.json", clock=clock)
    b = CanaryGuard(tmp_path / "canary.json", clock=clock)  # e.g. the agent and the CLI
    a.begin_attempt("k")
    with pytest.raises(CanaryBlocked):
        b.begin_attempt("k")
    a.abandon_attempt("k")  # network error: no verdict, reservation released, nothing recorded
    b.begin_attempt("k")
    b.record_success("k")
    assert a.blocked_until("k") is None


def test_canary_hold_escalates_on_consecutive_failures_and_success_resets_it(tmp_path):
    clock = Clock()
    g = CanaryGuard(tmp_path / "canary.json", clock=clock)
    key = "192.168.1.64:554"
    holds = []
    for _ in range(5):
        g.begin_attempt(key)
        g.record_failure(key, NO_ANSWER)
        with pytest.raises(CanaryBlocked) as e:
            g.begin_attempt(key)
        holds.append(e.value.wait_s)
        clock.t += e.value.wait_s + 1
    assert holds == [300, 1800, 7200, 43200, 43200]  # 5 min, 30 min, 2 h, then 12 h for every further failure
    assert "did not answer" in str(e.value)
    assert g.state(key).consecutive_failures == 5 and g.state(key).last_verdict == "no_answer"
    g.begin_attempt(key)
    g.record_success(key)
    g.begin_attempt(key)
    g.record_failure(key, REFUSED)
    with pytest.raises(CanaryBlocked) as e:
        g.begin_attempt(key)
    assert e.value.wait_s == 300 and "refused" in str(e.value)  # the escalation restarted after the success
    with pytest.raises(ValueError):
        g.record_failure(key, "maybe")


def test_refusal_of_the_stored_credential_is_sticky_until_a_success(tmp_path):
    clock = Clock()
    g = CanaryGuard(tmp_path / "canary.json", clock=clock)
    key = "192.168.1.64:554"
    g.begin_attempt(key, stored=True)
    g.record_failure(key, REFUSED, stored=True)
    clock.t += 30 * 86400  # long after every hold
    with pytest.raises(StoredCredentialRefused) as e:
        g.begin_attempt(key, stored=True)
    assert e.value.sticky and "recorder add" in str(e.value)
    with pytest.raises(StoredCredentialRefused):
        CanaryGuard(tmp_path / "canary.json", clock=clock).check(key, stored=True)  # survives an agent restart
    g.check(key)  # 'recorder add' (a new credential, not the stored one) may try once the hold is over
    g.begin_attempt(key)
    g.record_success(key)
    assert not g.stored_credential_refused(key)
    g.begin_attempt(key, stored=True)  # the agent may check again
    g.record_failure(key, NO_ANSWER, stored=True)  # an unanswered check is a failure, but not a sticky refusal
    assert not g.stored_credential_refused(key)
    clock.t += 301
    g.begin_attempt(key, stored=True)
