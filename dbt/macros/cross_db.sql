{#- Engine-specific SQL, one dispatch per difference. BigQuery is production, DuckDB is CI and
    local; default__ versions also cover Snowflake where the syntax allows. -#}

{# One row per day between two literal dates, column date_day. #}
{% macro date_spine_days(start_date, end_date) -%}
    {{ return(adapter.dispatch('date_spine_days', 'de_power_market')(start_date, end_date)) }}
{%- endmacro %}

{% macro bigquery__date_spine_days(start_date, end_date) -%}
    select date_day
    from unnest(generate_date_array(date '{{ start_date }}', date '{{ end_date }}')) as date_day
{%- endmacro %}

{% macro duckdb__date_spine_days(start_date, end_date) -%}
    select cast(gs.d as date) as date_day
    from generate_series(date '{{ start_date }}', date '{{ end_date }}', interval 1 day) as gs (d)
{%- endmacro %}

{% macro default__date_spine_days(start_date, end_date) -%}
    {%- set d0 = modules.datetime.date.fromisoformat(start_date) -%}
    {%- set d1 = modules.datetime.date.fromisoformat(end_date) -%}
    select dateadd(day, row_number() over (order by seq4()) - 1, '{{ start_date }}'::date) as date_day
    from table(generator(rowcount => {{ (d1 - d0).days + 1 }}))
{%- endmacro %}

{# ISO weekday, Monday = 1 ... Sunday = 7. #}
{% macro iso_weekday(d) -%}
    {{ return(adapter.dispatch('iso_weekday', 'de_power_market')(d)) }}
{%- endmacro %}
{% macro bigquery__iso_weekday(d) %}mod(extract(dayofweek from {{ d }}) + 5, 7) + 1{% endmacro %}
{% macro duckdb__iso_weekday(d) %}isodow({{ d }}){% endmacro %}
{% macro default__iso_weekday(d) %}dayofweekiso({{ d }}){% endmacro %}

{# ISO 8601 week number and week-numbering year. #}
{% macro iso_week(d) -%}
    {{ return(adapter.dispatch('iso_week', 'de_power_market')(d)) }}
{%- endmacro %}
{% macro bigquery__iso_week(d) %}extract(isoweek from {{ d }}){% endmacro %}
{% macro duckdb__iso_week(d) %}weekofyear({{ d }}){% endmacro %}
{% macro default__iso_week(d) %}weekiso({{ d }}){% endmacro %}

{% macro iso_year(d) -%}
    {{ return(adapter.dispatch('iso_year', 'de_power_market')(d)) }}
{%- endmacro %}
{% macro bigquery__iso_year(d) %}extract(isoyear from {{ d }}){% endmacro %}
{% macro duckdb__iso_year(d) %}isoyear({{ d }}){% endmacro %}
{% macro default__iso_year(d) %}yearofweekiso({{ d }}){% endmacro %}

{# Division that returns null instead of failing on zero. #}
{% macro safe_divide(numerator, denominator) -%}
    {{ return(adapter.dispatch('safe_divide', 'de_power_market')(numerator, denominator)) }}
{%- endmacro %}
{% macro bigquery__safe_divide(n, d) %}safe_divide({{ n }}, {{ d }}){% endmacro %}
{% macro default__safe_divide(n, d) %}({{ n }}) / nullif({{ d }}, 0){% endmacro %}
