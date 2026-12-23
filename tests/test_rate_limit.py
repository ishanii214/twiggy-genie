from app.rate_limit import RateLimiter


def test_each_client_is_limited_until_the_next_window():
    now = 0.0
    limiter = RateLimiter(limit=2, seconds=60, clock=lambda: now)

    assert [limiter.allow("a") for _ in range(3)] == [True, True, False]
    assert limiter.allow("b")

    now = 60.0
    assert limiter.allow("a")
