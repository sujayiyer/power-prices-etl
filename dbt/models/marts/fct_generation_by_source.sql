{#- Grain: one hour x one energy source, for stacked generation-mix charts. -#}
with generation as (
    select * from {{ ref('stg_smard__generation') }}
),

totals as (
    select
        hour_utc,
        total_generation_mwh
    from {{ ref('int_generation_hourly_wide') }}
)

select
    generation.hour_source_key,
    generation.hour_utc,
    generation.date_local as date_key,
    generation.hour_local as hour_of_day,
    generation.energy_source,
    generation.generation_mwh,
    {{ safe_divide('generation.generation_mwh', 'totals.total_generation_mwh') }}
        as share_of_generation
from generation
left join totals on generation.hour_utc = totals.hour_utc
