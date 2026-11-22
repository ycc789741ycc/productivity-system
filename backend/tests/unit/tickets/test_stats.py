"""Rules behind the progress page: attribution, leaf-only totals, hours."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from productivity_system.tickets.lifecycle import TicketPriority, TicketStatus
from productivity_system.tickets.stats import (
    Period,
    TicketFacts,
    WeekBucket,
    get_attention,
    get_goals,
    get_leaves,
    get_period_summary,
    get_plan_breakdown,
    get_slip_bucket_key,
    get_slip_days,
    get_slip_summary,
    get_ticket_stats,
    get_velocity_hours,
    get_week_buckets,
    is_planned,
)

# Mon Nov 9 – Mon Nov 16, 2026, UTC.
WEEK = Period(start=datetime(2026, 11, 9, tzinfo=UTC), end=datetime(2026, 11, 16, tzinfo=UTC))
NOW = datetime(2026, 11, 21, 12, tzinfo=UTC)


def day(n: int, hour: int = 0) -> datetime:
    """Nov ``n``, 2026 at ``hour`` UTC."""
    return datetime(2026, 11, n, hour, tzinfo=UTC)


def make(
    *,
    status: TicketStatus = TicketStatus.OPEN,
    priority: TicketPriority = TicketPriority.MEDIUM,
    start_at: datetime | None = None,
    due_at: datetime | None = None,
    resolved_at: datetime | None = None,
    estimate_minutes: int | None = None,
    parent_id: uuid.UUID | None = None,
    title: str = "t",
    first_doing_at: datetime | None = None,
    last_doing_at: datetime | None = None,
    is_archived: bool = False,
) -> TicketFacts:
    return TicketFacts(
        ticket_id=uuid.uuid4(),
        title=title,
        status=status,
        priority=priority,
        parent_id=parent_id,
        start_at=start_at or day(1),
        due_at=due_at,
        resolved_at=resolved_at,
        estimate_minutes=estimate_minutes,
        is_archived=is_archived,
        first_doing_at=first_doing_at,
        last_doing_at=last_doing_at,
    )


def done(resolved: datetime, **kwargs: object) -> TicketFacts:
    return make(status=TicketStatus.DONE, resolved_at=resolved, **kwargs)  # type: ignore[arg-type]


class TestAttribution:
    def test_due_date_decides_the_period(self) -> None:
        # Starts the week before, due inside the week: belongs to the week.
        assert is_planned(make(start_at=day(2), due_at=day(12)), WEEK)

    def test_start_date_is_used_without_a_due_date(self) -> None:
        assert is_planned(make(start_at=day(10)), WEEK)
        assert not is_planned(make(start_at=day(16)), WEEK)

    def test_period_end_is_exclusive(self) -> None:
        assert not is_planned(make(due_at=WEEK.end), WEEK)
        assert is_planned(make(due_at=WEEK.start), WEEK)

    def test_resolved_before_the_period_is_not_planned(self) -> None:
        early = done(day(8), due_at=day(12))
        assert not is_planned(early, WEEK)


class TestLeaves:
    def test_parents_are_left_out(self) -> None:
        parent = make(title="parent")
        child = make(parent_id=parent.ticket_id)
        assert get_leaves([parent, child]) == [child]

    def test_parent_estimate_never_counts(self) -> None:
        parent = done(day(10), estimate_minutes=960)
        child = done(day(10), estimate_minutes=60, parent_id=parent.ticket_id)
        stats = get_ticket_stats([parent, child], WEEK, now=NOW, weekly_capacity_hours=None)
        assert stats.current.done_count == 1
        assert stats.current.done_hours == 1


class TestPeriodSummary:
    def test_counts_hours_and_completion_rate(self) -> None:
        tickets = [
            done(day(10), estimate_minutes=240),
            done(day(11), estimate_minutes=30),
            done(day(12)),  # not estimated: counts as a ticket, adds no hours
            make(status=TicketStatus.FAILED, resolved_at=day(13), estimate_minutes=120),
            done(day(16), estimate_minutes=480),  # next week
        ]
        summary = get_period_summary(tickets, WEEK)
        assert summary.done_count == 3
        assert summary.done_hours == 4.5
        assert summary.failed_count == 1
        assert summary.failed_hours == 2
        assert summary.completion_rate == 0.75

    def test_completion_rate_is_none_when_nothing_resolved(self) -> None:
        assert get_period_summary([make(due_at=day(10))], WEEK).completion_rate is None

    def test_done_on_the_due_day_is_on_time(self) -> None:
        tickets = [
            done(day(12, 23), due_at=day(12)),  # late evening on the due day
            done(day(14), due_at=day(12)),  # two days late
            make(due_at=day(13)),  # never finished
        ]
        summary = get_period_summary(tickets, WEEK)
        assert summary.due_count == 3
        assert summary.on_time_count == 1

    def test_median_cycle_time_uses_first_doing(self) -> None:
        tickets = [
            done(day(10, 12), first_doing_at=day(10, 10)),  # 2 h
            done(day(11, 12), first_doing_at=day(11, 6)),  # 6 h
            done(day(12, 12), first_doing_at=day(11, 12)),  # 24 h
            done(day(12)),  # no history: ignored
        ]
        assert get_period_summary(tickets, WEEK).median_cycle_hours == 6


class TestPlanBreakdown:
    def test_planned_splits_into_done_failed_and_carried(self) -> None:
        tickets = [
            done(day(11), due_at=day(12), estimate_minutes=480),
            make(status=TicketStatus.FAILED, resolved_at=day(12), due_at=day(12)),
            make(status=TicketStatus.DOING, due_at=day(13), estimate_minutes=240),
            # Planned this week, finished after it ended: carried over.
            done(day(17), due_at=day(13), estimate_minutes=60),
            # Finished this week, planned for next: unplanned work.
            done(day(12), due_at=day(20), estimate_minutes=120),
        ]
        plan = get_plan_breakdown(tickets, WEEK)
        assert plan.planned_count == 4
        assert plan.planned_hours == 13
        assert plan.estimated_count == 3
        assert (plan.done_count, plan.done_hours) == (1, 8)
        assert (plan.failed_count, plan.failed_hours) == (1, 0)
        assert (plan.carried_count, plan.carried_hours) == (2, 5)
        assert (plan.unplanned_done_count, plan.unplanned_done_hours) == (1, 2)


class TestCapacity:
    def test_period_capacity_scales_with_length(self) -> None:
        month = Period(start=day(1), end=datetime(2026, 12, 1, tzinfo=UTC))
        stats = get_ticket_stats([], month, now=NOW, weekly_capacity_hours=35)
        assert stats.period_capacity_hours == pytest.approx(150)

    def test_no_capacity_without_a_setting(self) -> None:
        stats = get_ticket_stats([], WEEK, now=NOW, weekly_capacity_hours=None)
        assert stats.period_capacity_hours is None


class TestVelocity:
    def test_weeks_end_at_the_period_end(self) -> None:
        weeks = get_week_buckets([done(day(15), estimate_minutes=60)], WEEK.end, NOW)
        assert len(weeks) == 8
        assert weeks[-1].start == WEEK.start
        assert weeks[-1].done_hours == 1
        assert all(w.is_complete for w in weeks)

    def test_running_week_is_not_complete(self) -> None:
        this_week = Period(start=day(16), end=day(23))
        weeks = get_week_buckets([], this_week.end, NOW)
        assert not weeks[-1].is_complete
        assert weeks[-2].is_complete

    def _weeks(self, hours: list[float], complete: bool = True) -> list[WeekBucket]:
        return [
            WeekBucket(start=day(1), done_count=1, done_hours=h, is_complete=complete)
            for h in hours
        ]

    def test_median_of_the_last_six_full_weeks(self) -> None:
        # The two oldest weeks fall outside the last six.
        weeks = self._weeks([100, 100, 30, 26, 34, 22, 31, 29])
        assert get_velocity_hours(weeks) == 29.5

    def test_needs_three_weeks_with_work(self) -> None:
        assert get_velocity_hours(self._weeks([0, 0, 0, 0, 10, 12])) is None
        assert get_velocity_hours(self._weeks([0, 0, 0, 8, 10, 12])) == 4

    def test_running_week_is_left_out(self) -> None:
        weeks = self._weeks([10, 10, 10]) + self._weeks([90], complete=False)
        assert get_velocity_hours(weeks) == 10


class TestAttention:
    def test_overdue_before_stuck_and_resolved_ignored(self) -> None:
        overdue = make(title="late", due_at=day(18))
        stuck = make(title="stuck", status=TicketStatus.DOING, last_doing_at=day(15))
        recent = make(status=TicketStatus.DOING, last_doing_at=day(21))
        finished = done(day(19), due_at=day(18))
        items = get_attention([stuck, overdue, recent, finished], NOW)
        assert [(i.title, i.reason) for i in items] == [("late", "overdue"), ("stuck", "stuck")]

    def test_due_today_is_not_overdue(self) -> None:
        assert get_attention([make(due_at=day(21))], NOW) == []

    def test_stuck_threshold_follows_cycle_history(self) -> None:
        history = [done(day(10, 12), first_doing_at=day(10, 8))]  # 4 h median
        # Two days in Doing is far past 2 x 4 h, but under the 3-day fallback.
        doing = make(status=TicketStatus.DOING, last_doing_at=NOW - timedelta(days=2))
        assert [i.reason for i in get_attention([*history, doing], NOW)] == ["stuck"]
        assert get_attention([doing], NOW) == []

    def test_archived_tickets_are_skipped(self) -> None:
        assert get_attention([make(due_at=day(10), is_archived=True)], NOW) == []


class TestGoals:
    def test_rolls_up_direct_children(self) -> None:
        parent = make(title="Home")
        kids = [
            done(day(10), estimate_minutes=480, parent_id=parent.ticket_id),
            done(day(2), estimate_minutes=240, parent_id=parent.ticket_id),
            make(due_at=day(12), estimate_minutes=120, parent_id=parent.ticket_id),
        ]
        (goal,) = get_goals([parent, *kids], WEEK)
        assert goal.title == "Home"
        assert (goal.children_count, goal.children_done_count) == (3, 2)
        assert (goal.children_hours, goal.children_done_hours) == (14, 12)
        assert goal.done_in_period_count == 1

    def test_inactive_parents_are_left_out(self) -> None:
        parent = make()
        child = done(day(2), parent_id=parent.ticket_id)
        assert get_goals([parent, child], WEEK) == []

    def test_archived_parent_is_left_out(self) -> None:
        parent = replace(make(), is_archived=True)
        child = make(due_at=day(12), parent_id=parent.ticket_id)
        assert get_goals([parent, child], WEEK) == []


def test_days_cover_the_period() -> None:
    stats = get_ticket_stats(
        [done(day(12, 9), estimate_minutes=60)], WEEK, now=NOW, weekly_capacity_hours=None
    )
    assert len(stats.days) == 7
    assert [d.done_count for d in stats.days] == [0, 0, 0, 1, 0, 0, 0]
    assert stats.previous.done_count == 0


def test_sprint_plan_is_its_tickets_whatever_their_dates() -> None:
    sprint_id = uuid.uuid4()
    in_sprint_undated = replace(make(start_at=day(1), estimate_minutes=120), sprint_id=sprint_id)
    in_sprint_done = replace(
        make(
            status=TicketStatus.DONE,
            start_at=day(10),
            resolved_at=day(11),
            estimate_minutes=60,
        ),
        sprint_id=sprint_id,
    )
    # Due inside the week but in no sprint: not part of the sprint's plan.
    elsewhere = make(start_at=day(10), due_at=day(12), estimate_minutes=480)

    assert is_planned(in_sprint_undated, WEEK, sprint_id)
    assert not is_planned(elsewhere, WEEK, sprint_id)

    plan = get_plan_breakdown([in_sprint_undated, in_sprint_done, elsewhere], WEEK, sprint_id)
    assert (plan.planned_count, plan.planned_hours) == (2, 3)
    assert (plan.done_count, plan.carried_count) == (1, 1)

    stats = get_ticket_stats(
        [in_sprint_undated, in_sprint_done, elsewhere],
        WEEK,
        now=NOW,
        weekly_capacity_hours=None,
        sprint_id=sprint_id,
    )
    assert stats.plan.planned_count == 2


class TestSlip:
    """Days past the end of the due day, for Done tickets with a due date."""

    def test_slip_is_days_past_the_end_of_the_due_day(self) -> None:
        assert get_slip_days(day(10), day(10, 23)) == 0
        assert get_slip_days(day(10), day(11)) == 0
        assert get_slip_days(day(10), day(12, 12)) == 1.5

    def test_bucket_by_how_late(self) -> None:
        assert get_slip_bucket_key(done(day(10, 20), due_at=day(10))) == "on_time"
        assert get_slip_bucket_key(done(day(11, 12), due_at=day(10))) == "under_1_day"
        assert get_slip_bucket_key(done(day(13), due_at=day(10))) == "1_to_3_days"
        assert get_slip_bucket_key(done(day(17), due_at=day(10))) == "3_to_7_days"
        assert get_slip_bucket_key(done(day(19), due_at=day(10))) == "over_7_days"

    def test_summary_over_the_period_finishes(self) -> None:
        on_time = done(day(10, 9), due_at=day(10), estimate_minutes=60)
        half_day = done(day(11, 12), due_at=day(10), estimate_minutes=120, title="half")
        three_days = done(day(14), due_at=day(10), estimate_minutes=240, title="three")
        no_due = done(day(12))
        failed = make(status=TicketStatus.FAILED, resolved_at=day(12), due_at=day(9))
        outside = done(day(20), due_at=day(10))
        open_late = make(due_at=day(15))

        slip = get_slip_summary(
            [on_time, half_day, three_days, no_due, failed, outside, open_late], WEEK, NOW
        )

        assert slip.finished_count == 3
        assert slip.finished_hours == 7
        assert slip.late_count == 2
        assert slip.late_hours == 6
        assert slip.median_slip_days == 1.75
        assert slip.average_slip_days == 1.75
        assert slip.max_slip_days == 3
        assert {b.key: b.count for b in slip.buckets} == {
            "on_time": 1,
            "under_1_day": 1,
            "1_to_3_days": 0,
            "3_to_7_days": 1,
            "over_7_days": 0,
        }
        assert [t.title for t in slip.tickets] == ["three", "half"]
        assert slip.open_late_count == 1
        assert slip.open_max_slip_days == 5.5

    def test_nothing_late_has_no_slip_figures(self) -> None:
        slip = get_slip_summary([done(day(10, 9), due_at=day(10))], WEEK, NOW)
        assert slip.late_count == 0
        assert slip.median_slip_days is None
        assert slip.max_slip_days is None
        assert slip.tickets == []
        assert slip.open_max_slip_days is None

    def test_parents_and_archived_open_work_are_left_out(self) -> None:
        parent = done(day(14), due_at=day(10))
        child = done(day(10, 5), due_at=day(10), parent_id=parent.ticket_id)
        archived = make(due_at=day(2), is_archived=True)
        stats = get_ticket_stats(
            [parent, child, archived], WEEK, now=NOW, weekly_capacity_hours=None
        )
        assert stats.slip.finished_count == 1
        assert stats.slip.late_count == 0
        assert stats.slip.open_late_count == 0

    def test_previous_period_and_weekly_trend(self) -> None:
        before = done(day(5), due_at=day(2))
        now_late = done(day(13), due_at=day(10))
        slip = get_slip_summary([before, now_late], WEEK, NOW)
        assert slip.previous_median_slip_days == 2
        assert len(slip.weeks) == 8
        assert slip.weeks[-1].median_slip_days == 2
        assert slip.weeks[-1].late_count == 1
        assert slip.weeks[-2].median_slip_days == 2
        assert slip.weeks[0].median_slip_days is None
        assert slip.weeks[-1].is_complete

    def test_lists_the_latest_late_finishes(self) -> None:
        late = [done(day(11, h), due_at=day(1), title=str(h)) for h in range(1, 8)]
        slip = get_slip_summary(late, WEEK, NOW)
        # The five latest finishes, worst slip first.
        assert [t.title for t in slip.tickets] == ["7", "6", "5", "4", "3"]
