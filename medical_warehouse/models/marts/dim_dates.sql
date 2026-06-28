with bounds as (

    select
        min(message_date)::date as min_date,
        max(message_date)::date as max_date
    from {{ ref('stg_telegram_messages') }}

),

date_spine as (

    select generate_series(
        (select min_date from bounds),
        (select max_date from bounds),
        interval '1 day'
    )::date as date_day

)

select
    to_char(date_day, 'YYYYMMDD')::int                         as date_key,
    date_day,
    extract(year from date_day)::int                            as year,
    extract(month from date_day)::int                           as month,
    extract(day from date_day)::int                             as day,
    extract(dow from date_day)::int                             as day_of_week,
    trim(to_char(date_day, 'Day'))                              as day_name,
    trim(to_char(date_day, 'Month'))                            as month_name,
    case when extract(dow from date_day) in (0, 6) then true else false end as is_weekend

from date_spine
