with source as (
    select * from {{ source('smard', 'smard_load') }}
)

select
    timestamp_utc as hour_utc,
    timestamp_local,
    cast(substring(timestamp_local, 1, 10) as date) as date_local,
    cast(substring(timestamp_local, 12, 2) as {{ dbt.type_int() }}) as hour_local,
    cast(load_mwh as {{ dbt.type_float() }}) as load_mwh,
    _extracted_at as extracted_at
from source
