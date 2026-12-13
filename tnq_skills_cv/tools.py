"""Pure helpers for date intervals (no ORM), shared by the sync engine and tests."""
from datetime import timedelta


def merge_intervals(intervals, gap_days=0):
    """Merge date intervals.

    :param intervals: iterable of ``(start, end)`` or ``(start, end, flag)`` tuples
        (``datetime.date``; ``end >= start``). The optional third item is a
        boolean (e.g. "ongoing") that is OR-ed when intervals are merged.
    :param int gap_days: two intervals are merged when the number of days
        between the end of the first and the start of the next is
        ``<= gap_days`` (0 = merge only overlapping / same-day intervals,
        1 = also merge consecutive days, 60 = tolerate 59 idle days...).
    :return: sorted list of ``(start, end, flag)`` tuples.
    """
    items = []
    for item in intervals:
        start, end = item[0], item[1]
        flag = bool(item[2]) if len(item) > 2 else False
        if not start:
            continue
        end = end or start
        if end < start:
            start, end = end, start
        items.append((start, end, flag))
    items.sort(key=lambda i: (i[0], i[1]))
    result = []
    for start, end, flag in items:
        if result and (start - result[-1][1]).days <= gap_days:
            prev_start, prev_end, prev_flag = result[-1]
            result[-1] = (prev_start, max(prev_end, end), prev_flag or flag)
        else:
            result.append((start, end, flag))
    return result


def covered_days(intervals):
    """Number of distinct calendar days covered by ``intervals`` (inclusive bounds),
    overlapping intervals are counted once."""
    return sum((end - start).days + 1 for start, end, _flag in merge_intervals(intervals, 0))


def days_to_years(days):
    return round(days / 365.25, 1)


def overlap_days(a_start, a_end, b_start, b_end):
    start, end = max(a_start, b_start), min(a_end, b_end)
    return (end - start).days + 1 if end >= start else 0


def day_after(day):
    return day + timedelta(days=1)
