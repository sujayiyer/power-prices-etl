{#- Calendar from var dim_date_start to dim_date_end, with German nationwide public holidays
    from the seed. -#}
with spine as (
    {{ date_spine_days(var('dim_date_start'), var('dim_date_end')) }}
),

holidays as (
    select
        holiday_date,
        min(holiday_name) as holiday_name
    from {{ ref('de_public_holidays') }}
    group by holiday_date
),

calendar as (
    select
        spine.date_day,
        cast(extract(year from spine.date_day) as {{ dbt.type_int() }}) as year_number,
        cast(extract(quarter from spine.date_day) as {{ dbt.type_int() }}) as quarter_number,
        cast(extract(month from spine.date_day) as {{ dbt.type_int() }}) as month_number,
        cast(extract(day from spine.date_day) as {{ dbt.type_int() }}) as day_of_month,
        cast({{ iso_year('spine.date_day') }} as {{ dbt.type_int() }}) as iso_year,
        cast({{ iso_week('spine.date_day') }} as {{ dbt.type_int() }}) as iso_week,
        cast({{ iso_weekday('spine.date_day') }} as {{ dbt.type_int() }}) as iso_weekday,
        cast({{ dbt.date_trunc('month', 'spine.date_day') }} as date) as month_start_date,
        holidays.holiday_name,
        holidays.holiday_date is not null as is_public_holiday
    from spine
    left join holidays on spine.date_day = holidays.holiday_date
)

select
    date_day,
    year_number,
    quarter_number,
    month_number,
    case month_number
        when 1 then 'January'
        when 2 then 'February'
        when 3 then 'March'
        when 4 then 'April'
        when 5 then 'May'
        when 6 then 'June'
        when 7 then 'July'
        when 8 then 'August'
        when 9 then 'September'
        when 10 then 'October'
        when 11 then 'November'
        when 12 then 'December'
    end as month_name,
    month_start_date,
    day_of_month,
    iso_year,
    iso_week,
    iso_weekday,
    case iso_weekday
        when 1 then 'Monday'
        when 2 then 'Tuesday'
        when 3 then 'Wednesday'
        when 4 then 'Thursday'
        when 5 then 'Friday'
        when 6 then 'Saturday'
        when 7 then 'Sunday'
    end as day_name,
    iso_weekday >= 6 as is_weekend,
    is_public_holiday,
    holiday_name,
    iso_weekday < 6 and not is_public_holiday as is_working_day
from calendar
