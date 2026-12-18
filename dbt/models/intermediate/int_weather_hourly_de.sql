{#- Germany-wide weather per hour: simple average of the five locations. -#}
select
    hour_utc,
    timestamp_local,
    date_local,
    hour_local,
    avg(temperature_2m_c) as avg_temperature_2m_c,
    avg(wind_speed_100m_ms) as avg_wind_speed_100m_ms,
    avg(shortwave_radiation_wm2) as avg_shortwave_radiation_wm2,
    avg(sunshine_duration_s) as avg_sunshine_duration_s,
    count(*) as location_count
from {{ ref('stg_open_meteo__weather') }}
group by hour_utc, timestamp_local, date_local, hour_local
