{#- Grain: one German market hour. Price, load, generation by source, renewable share and
    Germany-wide weather, with keys to dim_date (date_key) and dim_hour (hour_of_day). -#}
with prices as (
    select * from {{ ref('stg_smard__prices') }}
),

grid_load as (
    select * from {{ ref('stg_smard__load') }}
),

generation as (
    select * from {{ ref('int_generation_hourly_wide') }}
),

weather as (
    select * from {{ ref('int_weather_hourly_de') }}
),

hours as (
    {% for cte in ["prices", "grid_load", "generation"] %}
        select
            hour_utc,
            timestamp_local,
            date_local,
            hour_local
        from {{ cte }}
        {% if not loop.last %}union distinct{% endif %}
    {% endfor %}
)

select
    hours.hour_utc,
    hours.date_local as date_key,
    hours.hour_local as hour_of_day,
    hours.timestamp_local,
    prices.price_eur_mwh,
    prices.price_eur_mwh < 0 as is_negative_price,
    grid_load.load_mwh,
    {% for name in energy_source_names() %}
        generation.{{ name }}_mwh,
    {% endfor %}
    generation.wind_onshore_mwh + generation.wind_offshore_mwh as wind_mwh,
    generation.total_generation_mwh,
    generation.renewable_generation_mwh,
    generation.renewable_share,
    grid_load.load_mwh - generation.wind_onshore_mwh - generation.wind_offshore_mwh
    - generation.solar_mwh as residual_load_mwh,
    weather.avg_temperature_2m_c,
    weather.avg_wind_speed_100m_ms,
    weather.avg_shortwave_radiation_wm2,
    weather.avg_sunshine_duration_s
from hours
left join prices on hours.hour_utc = prices.hour_utc
left join grid_load on hours.hour_utc = grid_load.hour_utc
left join generation on hours.hour_utc = generation.hour_utc
left join weather on hours.hour_utc = weather.hour_utc
