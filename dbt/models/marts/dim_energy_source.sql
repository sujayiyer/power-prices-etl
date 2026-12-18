{#- One row per SMARD generation source, from the energy_sources() macro. -#}
{% for s in energy_sources() %}
    select
        cast('{{ s.name }}' as {{ dbt.type_string() }}) as energy_source,
        cast('{{ s.label }}' as {{ dbt.type_string() }}) as energy_source_name,
        {{ s.is_renewable }} as is_renewable,
        cast('{{ s.fuel_group }}' as {{ dbt.type_string() }}) as fuel_group,
        cast({{ loop.index }} as {{ dbt.type_int() }}) as sort_order
    {% if not loop.last %}union all{% endif %}
{% endfor %}
