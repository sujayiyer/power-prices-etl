{#- One row per German day: price range and averages, energy totals and renewable share. -#}
with fct as (
    select * from {{ ref('fct_power_hourly') }}
),

daily as (
    select
        date_key,
        count(*) as hours_count,
        avg(price_eur_mwh) as avg_price_eur_mwh,
        min(price_eur_mwh) as min_price_eur_mwh,
        max(price_eur_mwh) as max_price_eur_mwh,
        sum(case when is_negative_price then 1 else 0 end) as negative_price_hours,
        sum(load_mwh) as load_mwh,
        sum(total_generation_mwh) as total_generation_mwh,
        sum(renewable_generation_mwh) as renewable_generation_mwh,
        sum(wind_mwh) as wind_mwh,
        sum(solar_mwh) as solar_mwh,
        avg(avg_temperature_2m_c) as avg_temperature_2m_c,
        avg(avg_wind_speed_100m_ms) as avg_wind_speed_100m_ms,
        sum(avg_sunshine_duration_s) / 3600.0 as sunshine_hours
    from fct
    group by date_key
)

select
    daily.date_key,
    dim_date.day_name,
    dim_date.is_working_day,
    cast(daily.hours_count as {{ dbt.type_int() }}) as hours_count,
    daily.avg_price_eur_mwh,
    daily.min_price_eur_mwh,
    daily.max_price_eur_mwh,
    cast(daily.negative_price_hours as {{ dbt.type_int() }}) as negative_price_hours,
    daily.load_mwh,
    daily.total_generation_mwh,
    daily.renewable_generation_mwh,
    {{ safe_divide('daily.renewable_generation_mwh', 'daily.total_generation_mwh') }}
        as renewable_share,
    daily.wind_mwh,
    daily.solar_mwh,
    daily.avg_temperature_2m_c,
    daily.avg_wind_speed_100m_ms,
    daily.sunshine_hours
from daily
inner join {{ ref('dim_date') }} as dim_date on daily.date_key = dim_date.date_day
