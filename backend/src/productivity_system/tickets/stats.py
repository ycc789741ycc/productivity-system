"""Progress metrics for a period, in ticket counts and estimated hours.

Pure functions over plain facts about a user's tickets, so every rule here
is unit-tested without a database. The rules (ADR 0006):

- Only leaf tickets (tickets with no children) count toward totals, so a
  parent and its children are never counted twice.
- A ticket belongs to the period that holds its ``due_at``, or its
  ``start_at`` when it has no due date. Its whole estimate lands there.
- Hours are estimated hours: only estimated tickets add to them.
- Periods are half-open, ``[start, end)``.
- For a sprint (ADR 0008) the plan is the sprint's tickets instead: a
  ticket is planned when it is in the sprint, whatever its dates.
"""

from __future__ import annotations

import math
import statistics
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from productivity_system.tickets.lifecycle import TicketPriority, TicketStatus

# A due date is a calendar day stored as its midnight; finishing at any
# time on that day still counts as on time.
_DUE_GRACE = timedelta(days=1)
# Weeks of history the velocity chart shows, and how many full weeks the
# velocity median uses.
HISTORY_WEEKS = 8
VELOCITY_WEEKS = 6
# Velocity is only suggested once this many of those weeks had estimated
# work done; fewer is too little history to plan on.
VELOCITY_MIN_WEEKS_WITH_WORK = 3
# A Doing ticket is "stuck" after this many median cycle times, but never
# sooner than the floor; with no cycle history the fallback applies.
_STUCK_FACTOR = 2
_STUCK_FLOOR = timedelta(days=1)
_STUCK_FALLBACK = timedelta(days=3)
ATTENTION_LIMIT = 6
GOALS_LIMIT = 6
# How many of the period's latest finishes the slip card lists.
SLIP_TICKETS_LIMIT = 5

_TERMINAL = frozenset({TicketStatus.DONE, TicketStatus.FAILED})
_PRIORITY_ORDER = (TicketPriority.HIGH, TicketPriority.MEDIUM, TicketPriority.LOW)


@dataclass(frozen=True)
class TicketFacts:
    """What the metrics need to know about one ticket."""

    ticket_id: uuid.UUID
    title: str
    status: TicketStatus
    priority: TicketPriority
    parent_id: uuid.UUID | None
    start_at: datetime
    due_at: datetime | None
    resolved_at: datetime | None
    estimate_minutes: int | None
    is_archived: bool = False
    # First and latest time the ticket entered Doing, from its history.
    first_doing_at: datetime | None = None
    last_doing_at: datetime | None = None
    sprint_id: uuid.UUID | None = None


@dataclass(frozen=True)
class Period:
    start: datetime
    end: datetime

    def is_containing(self, moment: datetime | None) -> bool:
        return moment is not None and self.start <= moment < self.end

    def get_previous(self) -> Period:
        return Period(start=self.start - (self.end - self.start), end=self.start)

    def get_days(self) -> float:
        return (self.end - self.start) / timedelta(days=1)


@dataclass(frozen=True)
class PeriodSummary:
    done_count: int
    failed_count: int
    done_hours: float
    failed_hours: float
    # Done / (Done + Failed); None when nothing was resolved.
    completion_rate: float | None
    # Planned tickets with a due date in the period, and how many of them
    # were Done by the end of their due day.
    due_count: int
    on_time_count: int
    # Median hours from first entering Doing to Done; None without history.
    median_cycle_hours: float | None


@dataclass(frozen=True)
class PlanBreakdown:
    planned_count: int
    planned_hours: float
    estimated_count: int
    done_count: int
    done_hours: float
    failed_count: int
    failed_hours: float
    carried_count: int
    carried_hours: float
    unplanned_done_count: int
    unplanned_done_hours: float


@dataclass(frozen=True)
class PriorityBreakdown:
    priority: TicketPriority
    planned_count: int
    done_count: int
    planned_hours: float
    done_hours: float


@dataclass(frozen=True)
class DayBucket:
    start: datetime
    done_count: int
    failed_count: int
    done_hours: float
    failed_hours: float


@dataclass(frozen=True)
class WeekBucket:
    start: datetime
    done_count: int
    done_hours: float
    # False while the week is still running.
    is_complete: bool


AttentionReason = Literal["overdue", "stuck"]


@dataclass(frozen=True)
class AttentionItem:
    ticket_id: uuid.UUID
    title: str
    status: TicketStatus
    priority: TicketPriority
    estimate_minutes: int | None
    reason: AttentionReason
    # The due date for an overdue ticket; when it entered Doing for a stuck one.
    since: datetime


@dataclass(frozen=True)
class GoalProgress:
    ticket_id: uuid.UUID
    title: str
    children_count: int
    children_done_count: int
    children_hours: float
    children_done_hours: float
    done_in_period_count: int


SlipBucketKey = Literal["on_time", "under_1_day", "1_to_3_days", "3_to_7_days", "over_7_days"]
# Upper bounds in days, exclusive; the last bucket is open-ended.
_SLIP_BUCKETS: tuple[tuple[SlipBucketKey, float], ...] = (
    ("under_1_day", 1),
    ("1_to_3_days", 3),
    ("3_to_7_days", 7),
    ("over_7_days", math.inf),
)


@dataclass(frozen=True)
class SlipBucket:
    key: SlipBucketKey
    count: int
    hours: float


@dataclass(frozen=True)
class SlipTicket:
    ticket_id: uuid.UUID
    title: str
    priority: TicketPriority
    estimate_minutes: int | None
    due_at: datetime
    resolved_at: datetime
    slip_days: float


@dataclass(frozen=True)
class SlipWeek:
    start: datetime
    finished_count: int
    late_count: int
    # Median slip of the week's late finishes; None when none were late.
    median_slip_days: float | None
    is_complete: bool


@dataclass(frozen=True)
class SlipSummary:
    """How far past their due date tickets finished.

    Counts Done leaf tickets with a due date resolved in the period. Slip
    is days past the end of the due day; on time is a slip of nothing.
    The median, average and worst are over the late finishes only.
    """

    finished_count: int
    finished_hours: float
    late_count: int
    late_hours: float
    median_slip_days: float | None
    average_slip_days: float | None
    max_slip_days: float | None
    previous_median_slip_days: float | None
    buckets: list[SlipBucket]
    # Late tickets that finished last, worst slip first.
    tickets: list[SlipTicket]
    # Open work already past its due day, as of now.
    open_late_count: int
    open_max_slip_days: float | None
    weeks: list[SlipWeek]


@dataclass(frozen=True)
class TicketStats:
    period: Period
    weekly_capacity_hours: int | None
    # Weekly capacity scaled to the period's length; None when not set.
    period_capacity_hours: float | None
    current: PeriodSummary
    previous: PeriodSummary
    plan: PlanBreakdown
    by_priority: list[PriorityBreakdown]
    days: list[DayBucket]
    weeks: list[WeekBucket]
    velocity_hours: float | None
    attention: list[AttentionItem]
    goals: list[GoalProgress]
    slip: SlipSummary


def get_hours(tickets: Iterable[TicketFacts]) -> float:
    """Sum of estimates in hours; unestimated tickets add nothing."""
    return sum(t.estimate_minutes for t in tickets if t.estimate_minutes is not None) / 60


def get_anchor(ticket: TicketFacts) -> datetime:
    """The moment that decides which period a ticket belongs to."""
    return ticket.due_at if ticket.due_at is not None else ticket.start_at


def get_leaves(tickets: Sequence[TicketFacts]) -> list[TicketFacts]:
    parent_ids = {t.parent_id for t in tickets if t.parent_id is not None}
    return [t for t in tickets if t.ticket_id not in parent_ids]


def is_planned(ticket: TicketFacts, period: Period, sprint_id: uuid.UUID | None = None) -> bool:
    """Scheduled in the period (or in the sprint, when given) and not already
    resolved before it began."""
    if sprint_id is not None:
        return ticket.sprint_id == sprint_id
    if not period.is_containing(get_anchor(ticket)):
        return False
    return ticket.resolved_at is None or ticket.resolved_at >= period.start


def is_resolved_in(ticket: TicketFacts, period: Period, status: TicketStatus) -> bool:
    return ticket.status == status and period.is_containing(ticket.resolved_at)


def is_on_time(ticket: TicketFacts) -> bool:
    return (
        ticket.status == TicketStatus.DONE
        and ticket.due_at is not None
        and ticket.resolved_at is not None
        and ticket.resolved_at < ticket.due_at + _DUE_GRACE
    )


def get_slip_days(due_at: datetime, finished_at: datetime) -> float:
    """Days past the end of the due day; zero when finished on time."""
    return max((finished_at - (due_at + _DUE_GRACE)) / timedelta(days=1), 0.0)


def is_finished_with_due_in(ticket: TicketFacts, period: Period) -> bool:
    return ticket.due_at is not None and is_resolved_in(ticket, period, TicketStatus.DONE)


def _get_late_slips(finished: Iterable[TicketFacts]) -> list[float]:
    return [
        get_slip_days(t.due_at, t.resolved_at)
        for t in finished
        if t.due_at is not None and t.resolved_at is not None and not is_on_time(t)
    ]


def _get_median_slip_days(leaves: Sequence[TicketFacts], period: Period) -> float | None:
    slips = _get_late_slips(t for t in leaves if is_finished_with_due_in(t, period))
    return statistics.median(slips) if slips else None


def get_slip_bucket_key(ticket: TicketFacts) -> SlipBucketKey:
    if is_on_time(ticket) or ticket.due_at is None or ticket.resolved_at is None:
        return "on_time"
    slip = get_slip_days(ticket.due_at, ticket.resolved_at)
    return next(key for key, bound in _SLIP_BUCKETS if slip < bound)


def get_slip_weeks(leaves: Sequence[TicketFacts], end: datetime, now: datetime) -> list[SlipWeek]:
    """Slip over the HISTORY_WEEKS seven-day windows that end at ``end``."""
    weeks: list[SlipWeek] = []
    for index in range(HISTORY_WEEKS, 0, -1):
        week = Period(start=end - timedelta(weeks=index), end=end - timedelta(weeks=index - 1))
        finished = [t for t in leaves if is_finished_with_due_in(t, week)]
        slips = _get_late_slips(finished)
        weeks.append(
            SlipWeek(
                start=week.start,
                finished_count=len(finished),
                late_count=len(slips),
                median_slip_days=statistics.median(slips) if slips else None,
                is_complete=week.end <= now,
            )
        )
    return weeks


def get_slip_summary(leaves: Sequence[TicketFacts], period: Period, now: datetime) -> SlipSummary:
    finished = [t for t in leaves if is_finished_with_due_in(t, period)]
    late = [t for t in finished if not is_on_time(t)]
    slips = _get_late_slips(late)
    keys = [get_slip_bucket_key(t) for t in finished]
    buckets = [
        SlipBucket(
            key=key,
            count=keys.count(key),
            hours=get_hours(t for t, k in zip(finished, keys, strict=True) if k == key),
        )
        for key in ("on_time", *(k for k, _ in _SLIP_BUCKETS))
    ]
    late_tickets = sorted(
        (
            SlipTicket(
                ticket_id=t.ticket_id,
                title=t.title,
                priority=t.priority,
                estimate_minutes=t.estimate_minutes,
                due_at=t.due_at,
                resolved_at=t.resolved_at,
                slip_days=get_slip_days(t.due_at, t.resolved_at),
            )
            for t in late
            if t.due_at is not None and t.resolved_at is not None
        ),
        key=lambda item: item.resolved_at,
        reverse=True,
    )[:SLIP_TICKETS_LIMIT]
    late_tickets.sort(key=lambda item: -item.slip_days)
    open_slips = [
        get_slip_days(t.due_at, now)
        for t in leaves
        if t.status not in _TERMINAL
        and not t.is_archived
        and t.due_at is not None
        and t.due_at + _DUE_GRACE <= now
    ]
    return SlipSummary(
        finished_count=len(finished),
        finished_hours=get_hours(finished),
        late_count=len(late),
        late_hours=get_hours(late),
        median_slip_days=statistics.median(slips) if slips else None,
        average_slip_days=statistics.fmean(slips) if slips else None,
        max_slip_days=max(slips) if slips else None,
        previous_median_slip_days=_get_median_slip_days(leaves, period.get_previous()),
        buckets=buckets,
        tickets=late_tickets,
        open_late_count=len(open_slips),
        open_max_slip_days=max(open_slips) if open_slips else None,
        weeks=get_slip_weeks(leaves, period.end, now),
    )


def get_cycle_hours(ticket: TicketFacts) -> float | None:
    """Hours from first entering Doing to Done, when history has both."""
    if ticket.status != TicketStatus.DONE or ticket.resolved_at is None:
        return None
    if ticket.first_doing_at is None or ticket.first_doing_at > ticket.resolved_at:
        return None
    return (ticket.resolved_at - ticket.first_doing_at) / timedelta(hours=1)


def get_median_cycle_hours(tickets: Iterable[TicketFacts]) -> float | None:
    cycles = [c for c in (get_cycle_hours(t) for t in tickets) if c is not None]
    return statistics.median(cycles) if cycles else None


def get_period_summary(
    leaves: Sequence[TicketFacts], period: Period, sprint_id: uuid.UUID | None = None
) -> PeriodSummary:
    done = [t for t in leaves if is_resolved_in(t, period, TicketStatus.DONE)]
    failed = [t for t in leaves if is_resolved_in(t, period, TicketStatus.FAILED)]
    resolved_count = len(done) + len(failed)
    due = [
        t
        for t in leaves
        if is_planned(t, period, sprint_id)
        and t.due_at is not None
        and period.is_containing(t.due_at)
    ]
    return PeriodSummary(
        done_count=len(done),
        failed_count=len(failed),
        done_hours=get_hours(done),
        failed_hours=get_hours(failed),
        completion_rate=len(done) / resolved_count if resolved_count else None,
        due_count=len(due),
        on_time_count=sum(1 for t in due if is_on_time(t)),
        median_cycle_hours=get_median_cycle_hours(done),
    )


def get_plan_breakdown(
    leaves: Sequence[TicketFacts], period: Period, sprint_id: uuid.UUID | None = None
) -> PlanBreakdown:
    planned = [t for t in leaves if is_planned(t, period, sprint_id)]
    planned_ids = {t.ticket_id for t in planned}
    done = [t for t in planned if is_resolved_in(t, period, TicketStatus.DONE)]
    failed = [t for t in planned if is_resolved_in(t, period, TicketStatus.FAILED)]
    resolved_ids = {t.ticket_id for t in done} | {t.ticket_id for t in failed}
    carried = [t for t in planned if t.ticket_id not in resolved_ids]
    unplanned_done = [
        t
        for t in leaves
        if t.ticket_id not in planned_ids and is_resolved_in(t, period, TicketStatus.DONE)
    ]
    return PlanBreakdown(
        planned_count=len(planned),
        planned_hours=get_hours(planned),
        estimated_count=sum(1 for t in planned if t.estimate_minutes is not None),
        done_count=len(done),
        done_hours=get_hours(done),
        failed_count=len(failed),
        failed_hours=get_hours(failed),
        carried_count=len(carried),
        carried_hours=get_hours(carried),
        unplanned_done_count=len(unplanned_done),
        unplanned_done_hours=get_hours(unplanned_done),
    )


def get_priority_breakdown(
    leaves: Sequence[TicketFacts], period: Period, sprint_id: uuid.UUID | None = None
) -> list[PriorityBreakdown]:
    rows: list[PriorityBreakdown] = []
    for priority in _PRIORITY_ORDER:
        planned = [t for t in leaves if t.priority == priority and is_planned(t, period, sprint_id)]
        done = [t for t in planned if is_resolved_in(t, period, TicketStatus.DONE)]
        rows.append(
            PriorityBreakdown(
                priority=priority,
                planned_count=len(planned),
                done_count=len(done),
                planned_hours=get_hours(planned),
                done_hours=get_hours(done),
            )
        )
    return rows


def get_day_buckets(leaves: Sequence[TicketFacts], period: Period) -> list[DayBucket]:
    buckets: list[DayBucket] = []
    for index in range(math.ceil(period.get_days())):
        start = period.start + timedelta(days=index)
        day = Period(start=start, end=min(start + timedelta(days=1), period.end))
        done = [t for t in leaves if is_resolved_in(t, day, TicketStatus.DONE)]
        failed = [t for t in leaves if is_resolved_in(t, day, TicketStatus.FAILED)]
        buckets.append(
            DayBucket(
                start=start,
                done_count=len(done),
                failed_count=len(failed),
                done_hours=get_hours(done),
                failed_hours=get_hours(failed),
            )
        )
    return buckets


def get_week_buckets(
    leaves: Sequence[TicketFacts], end: datetime, now: datetime
) -> list[WeekBucket]:
    """The HISTORY_WEEKS seven-day windows that end at ``end``, oldest first."""
    buckets: list[WeekBucket] = []
    for index in range(HISTORY_WEEKS, 0, -1):
        week = Period(start=end - timedelta(weeks=index), end=end - timedelta(weeks=index - 1))
        done = [t for t in leaves if is_resolved_in(t, week, TicketStatus.DONE)]
        buckets.append(
            WeekBucket(
                start=week.start,
                done_count=len(done),
                done_hours=get_hours(done),
                is_complete=week.end <= now,
            )
        )
    return buckets


def get_velocity_hours(weeks: Sequence[WeekBucket]) -> float | None:
    """Median estimated hours done per week over the last full weeks."""
    complete = [w for w in weeks if w.is_complete][-VELOCITY_WEEKS:]
    if sum(1 for w in complete if w.done_hours > 0) < VELOCITY_MIN_WEEKS_WITH_WORK:
        return None
    return statistics.median(w.done_hours for w in complete)


def get_attention(leaves: Sequence[TicketFacts], now: datetime) -> list[AttentionItem]:
    """Open work that is overdue, or has sat in Doing far past the usual."""
    median = get_median_cycle_hours(leaves)
    stuck_after = (
        max(timedelta(hours=median * _STUCK_FACTOR), _STUCK_FLOOR)
        if median is not None
        else _STUCK_FALLBACK
    )
    overdue: list[AttentionItem] = []
    stuck: list[AttentionItem] = []
    for t in leaves:
        if t.status in _TERMINAL or t.is_archived:
            continue
        if t.due_at is not None and t.due_at + _DUE_GRACE <= now:
            overdue.append(_get_attention_item(t, "overdue", t.due_at))
        elif (
            t.status == TicketStatus.DOING
            and t.last_doing_at is not None
            and now - t.last_doing_at > stuck_after
        ):
            stuck.append(_get_attention_item(t, "stuck", t.last_doing_at))
    overdue.sort(key=lambda item: item.since)
    stuck.sort(key=lambda item: item.since)
    return (overdue + stuck)[:ATTENTION_LIMIT]


def _get_attention_item(
    ticket: TicketFacts, reason: AttentionReason, since: datetime
) -> AttentionItem:
    return AttentionItem(
        ticket_id=ticket.ticket_id,
        title=ticket.title,
        status=ticket.status,
        priority=ticket.priority,
        estimate_minutes=ticket.estimate_minutes,
        reason=reason,
        since=since,
    )


def get_goals(
    tickets: Sequence[TicketFacts], period: Period, sprint_id: uuid.UUID | None = None
) -> list[GoalProgress]:
    """Parent tickets whose children were scheduled or resolved in the period."""
    children_by_parent: dict[uuid.UUID, list[TicketFacts]] = {}
    for t in tickets:
        if t.parent_id is not None:
            children_by_parent.setdefault(t.parent_id, []).append(t)

    goals: list[GoalProgress] = []
    for parent in tickets:
        children = children_by_parent.get(parent.ticket_id)
        if not children or parent.is_archived:
            continue
        is_active = any(
            is_planned(c, period, sprint_id)
            or (c.status in _TERMINAL and period.is_containing(c.resolved_at))
            for c in children
        )
        if not is_active:
            continue
        done = [c for c in children if c.status == TicketStatus.DONE]
        goals.append(
            GoalProgress(
                ticket_id=parent.ticket_id,
                title=parent.title,
                children_count=len(children),
                children_done_count=len(done),
                children_hours=get_hours(children),
                children_done_hours=get_hours(done),
                done_in_period_count=sum(
                    1 for c in done if is_resolved_in(c, period, TicketStatus.DONE)
                ),
            )
        )
    goals.sort(key=lambda g: (-g.done_in_period_count, g.title.lower()))
    return goals[:GOALS_LIMIT]


def get_ticket_stats(
    tickets: Sequence[TicketFacts],
    period: Period,
    *,
    now: datetime,
    weekly_capacity_hours: int | None,
    sprint_id: uuid.UUID | None = None,
) -> TicketStats:
    """``sprint_id`` makes the plan that sprint's tickets (ADR 0008); the
    previous period and the weekly history keep the date rule."""
    leaves = get_leaves(tickets)
    weeks = get_week_buckets(leaves, period.end, now)
    return TicketStats(
        period=period,
        weekly_capacity_hours=weekly_capacity_hours,
        period_capacity_hours=(
            weekly_capacity_hours * period.get_days() / 7
            if weekly_capacity_hours is not None
            else None
        ),
        current=get_period_summary(leaves, period, sprint_id),
        previous=get_period_summary(leaves, period.get_previous()),
        plan=get_plan_breakdown(leaves, period, sprint_id),
        by_priority=get_priority_breakdown(leaves, period, sprint_id),
        days=get_day_buckets(leaves, period),
        weeks=weeks,
        velocity_hours=get_velocity_hours(weeks),
        attention=get_attention(leaves, now),
        goals=get_goals(tickets, period, sprint_id),
        slip=get_slip_summary(leaves, period, now),
    )
