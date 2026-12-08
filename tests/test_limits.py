"""Tests for the rate limiter and replay guard."""

from server.limits import RateLimiter, ReplayGuard


def test_rate_limiter_allows_up_to_the_limit_then_blocks(clock):
    limiter = RateLimiter(max_events=3, window_seconds=60, clock=clock)
    assert [limiter.allow("alice") for _ in range(4)] == [True, True, True, False]


def test_rate_limiter_allows_again_after_the_window_passes(clock):
    limiter = RateLimiter(max_events=1, window_seconds=60, clock=clock)
    assert limiter.allow("alice")
    clock.advance(59)
    assert not limiter.allow("alice")
    clock.advance(1)
    assert limiter.allow("alice")


def test_rate_limiter_counts_each_user_separately(clock):
    limiter = RateLimiter(max_events=1, window_seconds=60, clock=clock)
    assert limiter.allow("alice")
    assert limiter.allow("bob")
    assert not limiter.allow("alice")


def test_replay_guard_rejects_a_repeated_signature(clock):
    guard = ReplayGuard(window_seconds=600, clock=clock)
    assert guard.first_use("sig-1")
    assert not guard.first_use("sig-1")
    assert guard.first_use("sig-2")


def test_replay_guard_forgets_signatures_after_the_window(clock):
    guard = ReplayGuard(window_seconds=600, clock=clock)
    guard.first_use("sig-1")
    clock.advance(601)
    assert guard.first_use("sig-1")
