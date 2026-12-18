{#- Hours of the German local day. Peak is 08:00-20:00, the EEX peak window. -#}
with hours as (
    {% for h in range(24) %}
        select cast({{ h }} as {{ dbt.type_int() }}) as hour_of_day
        {% if not loop.last %}union all{% endif %}
    {% endfor %}
)

select
    hour_of_day,
    {{ dbt.concat([dbt.right("concat('0', cast(hour_of_day as " ~ dbt.type_string() ~ "))", 2), "':00'"]) }}
        as hour_label,
    hour_of_day >= {{ var('peak_hour_start') }} and hour_of_day < {{ var('peak_hour_end') }}
        as is_peak_hour,
    case
        when hour_of_day >= {{ var('peak_hour_start') }} and hour_of_day < {{ var('peak_hour_end') }}
            then 'peak'
        else 'off-peak'
    end as peak_period,
    case
        when hour_of_day < 6 then 'night'
        when hour_of_day < 10 then 'morning'
        when hour_of_day < 16 then 'midday'
        when hour_of_day < 21 then 'evening'
        else 'night'
    end as day_part
from hours
