from datetime import UTC, datetime, timedelta

import pytest

from app.models import Order
from app.services.tracking import build_timeline, can_cancel

PLACED_AT = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)


def after(seconds):
    return PLACED_AT + timedelta(seconds=seconds)


@pytest.mark.parametrize(
    ("seconds", "status", "cancellable"),
    [
        (0, "PLACED", True),
        (19, "PLACED", True),
        (20, "ACCEPTED", True),
        (59, "ACCEPTED", True),
        (60, "PREPARING", False),
        (90, "OUT_FOR_DELIVERY", False),
        (120, "DELIVERED", False),
        (86400, "DELIVERED", False),
    ],
)
def test_status_follows_the_clock(seconds, status, cancellable):
    timeline = build_timeline(PLACED_AT, None, after(seconds))

    assert [step.status for step in timeline if step.reached][-1] == status
    assert len(timeline) == 5
    assert can_cancel(Order(placed_at=PLACED_AT), after(seconds)) is cancellable


def test_cancelled_order_never_moves_on():
    timeline = build_timeline(PLACED_AT, after(30), after(500))

    assert [step.status for step in timeline] == ["PLACED", "ACCEPTED", "CANCELLED"]
    assert all(step.reached for step in timeline)
