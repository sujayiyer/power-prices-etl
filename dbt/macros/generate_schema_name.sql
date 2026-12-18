{#- Use the folder's schema name as-is (staging, intermediate, marts, reports, seeds),
    so BigQuery datasets and DuckDB schemas have the same, readable names. -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
