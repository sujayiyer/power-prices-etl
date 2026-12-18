"""Days covered by the recorded API fixtures."""

from datetime import date

from etl.timeutils import date_range

# 14 consecutive days for the CI dataset; includes the spring clock change (2024-03-31, 23 h).
CI_DAYS = date_range(date(2024, 3, 25), date(2024, 4, 7))
# Plus the autumn clock change (25 h) for extractor tests.
ALL_DAYS = [*CI_DAYS, date(2024, 10, 27)]
