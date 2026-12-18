with source as (
    select * from {{ source('open_meteo', 'weather_hourly') }}
)

select
    {{ dbt.concat(["location", "'|'", "cast(timestamp_utc as " ~ dbt.type_string() ~ ")"]) }}
        as location_hour_key,
    location,
    latitude,
    longitude,
    timestamp_utc as hour_utc,
    timestamp_local,
    cast(substring(timestamp_local, 1, 10) as date) as date_local,
    cast(substring(timestamp_local, 12, 2) as {{ dbt.type_int() }}) as hour_local,
    cast(temperature_2m_c as {{ dbt.type_float() }}) as temperature_2m_c,
    cast(wind_speed_100m_ms as {{ dbt.type_float() }}) as wind_speed_100m_ms,
    cast(shortwave_radiation_wm2 as {{ dbt.type_float() }}) as shortwave_radiation_wm2,
    cast(sunshine_duration_s as {{ dbt.type_float() }}) as sunshine_duration_s,
    _extracted_at as extracted_at
from source
