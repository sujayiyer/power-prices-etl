{{ config(severity='warn') }}
-- Hours where total net generation differs from grid load by more than 20%.
-- Some gap is normal (cross-border trade, own consumption); a large one points at missing data.
select
    hour_utc,
    total_generation_mwh,
    load_mwh
from {{ ref('fct_power_hourly') }}
where
    load_mwh > 0
    and abs(total_generation_mwh - load_mwh) > 0.2 * load_mwh
