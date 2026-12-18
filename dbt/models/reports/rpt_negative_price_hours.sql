{#- Every hour with a negative day-ahead price, with the renewable share and weather that
    came with it. -#}
select
    fct.hour_utc,
    fct.date_key,
    fct.hour_of_day,
    fct.timestamp_local,
    dim_date.month_start_date,
    dim_date.year_number,
    dim_date.day_name,
    dim_date.is_weekend,
    dim_date.is_public_holiday,
    fct.price_eur_mwh,
    fct.load_mwh,
    fct.wind_mwh,
    fct.solar_mwh,
    fct.total_generation_mwh,
    fct.renewable_share,
    fct.residual_load_mwh,
    fct.avg_wind_speed_100m_ms,
    fct.avg_shortwave_radiation_wm2,
    fct.avg_temperature_2m_c
from {{ ref('fct_power_hourly') }} as fct
inner join {{ ref('dim_date') }} as dim_date on fct.date_key = dim_date.date_day
where fct.price_eur_mwh < 0
