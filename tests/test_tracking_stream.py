from datetime import UTC, datetime, timedelta

from app.services.tracking import remaining_milestone_delays, snapshot_at


def test_snapshot_at_advances_without_database():
    placed = datetime(2026, 12, 26, 12, 0, 0, tzinfo=UTC)

    at_start = snapshot_at(
        order_id="ORD_1",
        restaurant_name="Dosa Hub",
        total=250,
        eta_minutes=25,
        placed_at=placed,
        cancelled_at=None,
        now=placed,
    )
    assert at_start.status == "PLACED"
    assert at_start.can_cancel is True
    delays = remaining_milestone_delays(at_start, placed)
    assert [int(seconds) for _, seconds in delays] == [20, 60, 90, 120]

    at_preparing = snapshot_at(
        order_id="ORD_1",
        restaurant_name="Dosa Hub",
        total=250,
        eta_minutes=25,
        placed_at=placed,
        cancelled_at=None,
        now=placed + timedelta(seconds=60),
    )
    assert at_preparing.status == "PREPARING"
    assert at_preparing.can_cancel is False
    assert [int(seconds) for _, seconds in remaining_milestone_delays(at_preparing, placed + timedelta(seconds=60))] == [30, 60]

    at_delivered = snapshot_at(
        order_id="ORD_1",
        restaurant_name="Dosa Hub",
        total=250,
        eta_minutes=25,
        placed_at=placed,
        cancelled_at=None,
        now=placed + timedelta(seconds=120),
    )
    assert at_delivered.status == "DELIVERED"
    assert remaining_milestone_delays(at_delivered, placed + timedelta(seconds=120)) == []


def test_cancelled_order_emits_no_future_delays():
    placed = datetime(2026, 12, 26, 12, 0, 0, tzinfo=UTC)
    cancelled = placed + timedelta(seconds=15)
    snap = snapshot_at(
        order_id="ORD_2",
        restaurant_name="Dosa Hub",
        total=250,
        eta_minutes=25,
        placed_at=placed,
        cancelled_at=cancelled,
        now=cancelled,
    )
    assert snap.status == "CANCELLED"
    assert snap.can_cancel is False
    assert remaining_milestone_delays(snap, cancelled) == []
