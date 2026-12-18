{#- Single definition of the SMARD generation sources: used to unpivot staging, pivot the
    wide intermediate model and build dim_energy_source. -#}
{% macro energy_sources() %}
    {{ return([
        {"name": "wind_onshore", "label": "Wind onshore", "is_renewable": true, "fuel_group": "wind"},
        {"name": "wind_offshore", "label": "Wind offshore", "is_renewable": true, "fuel_group": "wind"},
        {"name": "solar", "label": "Solar PV", "is_renewable": true, "fuel_group": "solar"},
        {"name": "biomass", "label": "Biomass", "is_renewable": true, "fuel_group": "bioenergy"},
        {"name": "hydro", "label": "Hydro", "is_renewable": true, "fuel_group": "hydro"},
        {"name": "other_renewables", "label": "Other renewables", "is_renewable": true, "fuel_group": "other renewables"},
        {"name": "lignite", "label": "Lignite", "is_renewable": false, "fuel_group": "coal"},
        {"name": "hard_coal", "label": "Hard coal", "is_renewable": false, "fuel_group": "coal"},
        {"name": "gas", "label": "Natural gas", "is_renewable": false, "fuel_group": "gas"},
        {"name": "nuclear", "label": "Nuclear", "is_renewable": false, "fuel_group": "nuclear"},
        {"name": "pumped_storage", "label": "Pumped storage", "is_renewable": false, "fuel_group": "storage"},
        {"name": "other_conventional", "label": "Other conventional", "is_renewable": false, "fuel_group": "other conventional"}
    ]) }}
{% endmacro %}

{% macro energy_source_names(renewable_only=false) %}
    {%- set names = [] -%}
    {%- for s in energy_sources() if (s.is_renewable or not renewable_only) -%}
        {%- do names.append(s.name) -%}
    {%- endfor -%}
    {{ return(names) }}
{% endmacro %}
