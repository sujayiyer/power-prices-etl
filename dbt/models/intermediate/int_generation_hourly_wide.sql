{#- Pivot back to one row per hour with a column per energy source, plus totals and the
    renewable share of generation. -#}
with generation as (
    select * from {{ ref('stg_smard__generation') }}
),

wide as (
    select
        hour_utc,
        timestamp_local,
        date_local,
        hour_local,
        {% for name in energy_source_names() %}
            sum(case when energy_source = '{{ name }}' then generation_mwh end) as {{ name }}_mwh,
        {% endfor %}
        sum(generation_mwh) as total_generation_mwh,
        sum(
            case
                when
                    energy_source in (
                        {%- for name in energy_source_names(renewable_only=true) %}
                            '{{ name }}'{% if not loop.last %},{% endif %}
                        {%- endfor %}
                    )
                    then generation_mwh
            end
        ) as renewable_generation_mwh
    from generation
    group by hour_utc, timestamp_local, date_local, hour_local
)

select
    *,
    {{ safe_divide('renewable_generation_mwh', 'total_generation_mwh') }} as renewable_share
from wide
