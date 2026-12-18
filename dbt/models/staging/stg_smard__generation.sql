{#- Unpivot the wide raw table to one row per hour per energy source. SMARD hourly values
    are already energy per hour in MWh; the cast just fixes the type. -#}
with source as (
    select * from {{ source('smard', 'smard_generation') }}
),

unpivoted as (
    {% for name in energy_source_names() %}
        select
            timestamp_utc,
            timestamp_local,
            _extracted_at,
            '{{ name }}' as energy_source,
            cast({{ name }} as {{ dbt.type_float() }}) as generation_mwh
        from source
        {% if not loop.last %}union all{% endif %}
    {% endfor %}
)

select
    {{ dbt.concat(["cast(timestamp_utc as " ~ dbt.type_string() ~ ")", "'|'", "energy_source"]) }}
        as hour_source_key,
    timestamp_utc as hour_utc,
    timestamp_local,
    cast(substring(timestamp_local, 1, 10) as date) as date_local,
    cast(substring(timestamp_local, 12, 2) as {{ dbt.type_int() }}) as hour_local,
    energy_source,
    generation_mwh,
    _extracted_at as extracted_at
from unpivoted
