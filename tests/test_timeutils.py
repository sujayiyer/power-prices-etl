from datetime import UTC, date, datetime

from etl.timeutils import expected_hours, hours_of_day, last_n_days, local_day_bounds_utc


def test_normal_day_has_24_hours():
    assert expected_hours(date(2024, 6, 1)) == 24


def test_spring_forward_has_23_hours():
    assert expected_hours(date(2024, 3, 31)) == 23


def test_fall_back_has_25_hours():
    assert expected_hours(date(2024, 10, 27)) == 25


def test_local_day_bounds_are_utc():
    start, end = local_day_bounds_utc(date(2024, 1, 15))
    assert start == datetime(2024, 1, 14, 23, tzinfo=UTC)
    assert end == datetime(2024, 1, 15, 23, tzinfo=UTC)
    assert hours_of_day(date(2024, 1, 15))[0] == start


def test_last_n_days_excludes_today():
    assert last_n_days(3, today=date(2024, 1, 10)) == [
        date(2024, 1, 7),
        date(2024, 1, 8),
        date(2024, 1, 9),
    ]
