from datetime import date

import pytest

from climeproof.config import load_settings


def test_recent_window_rolls_with_the_calendar():
    p = load_settings(today=date(2026, 10, 16)).periods
    assert (p.recent_label, p.trend_label, p.records_end) == (
        "2011-2025",
        "1996-2025",
        "2026-10-15",
    )
    p = load_settings(today=date(2027, 4, 5)).periods  # after the 60-day rollover lag
    assert (p.recent_label, p.trend_label) == ("2012-2026", "1997-2026")


def test_pinned_end_year_recreates_an_earlier_run():
    s = load_settings(today=date(2026, 10, 16))
    s.periods.end_year = 2024
    s.periods.resolve(date(2026, 10, 16))
    assert (s.periods.recent_label, s.periods.records_end) == ("2010-2024", "2024-12-31")


def test_end_year_must_be_complete():
    s = load_settings(today=date(2026, 10, 16))
    s.periods.end_year = 2026
    with pytest.raises(ValueError):
        s.periods.resolve(date(2026, 10, 16))


def test_window_rolls_only_after_the_lag():
    s = load_settings(today=date(2026, 10, 16))
    assert s.periods.rollover_lag_days == 60  # pipeline.toml default
    for today, recent, records in [
        (date(2027, 1, 5), "2011-2025", "2027-01-04"),  # January: previous window still in use
        (date(2027, 3, 1), "2011-2025", "2027-02-28"),  # day 60 of the year
        (date(2027, 3, 2), "2012-2026", "2027-03-01"),  # day 61: rolled
    ]:
        s.periods.resolve(today)
        assert (s.periods.recent_label, s.periods.records_end) == (recent, records), today
    assert s.periods.trend_label == "1997-2026"


def test_zero_lag_rolls_on_january_1():
    s = load_settings(today=date(2026, 10, 16))
    s.periods.rollover_lag_days = 0
    s.periods.resolve(date(2027, 1, 1))
    assert s.periods.recent_label == "2012-2026"


def test_pinned_end_year_ignores_the_lag():
    s = load_settings(today=date(2026, 10, 16))
    s.periods.end_year = 2026
    s.periods.resolve(date(2027, 1, 5))  # complete, though the live window hasn't rolled yet
    assert (s.periods.recent_label, s.periods.records_end) == ("2012-2026", "2026-12-31")
