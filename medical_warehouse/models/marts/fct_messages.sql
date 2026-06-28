with messages as (

    select * from {{ ref('stg_telegram_messages') }}

),

channels as (

    select channel_key, channel_name from {{ ref('dim_channels') }}

),

dates as (

    select date_key, date_day from {{ ref('dim_dates') }}

)

select
    m.message_id,
    c.channel_key,
    d.date_key,
    m.message_date,
    m.message_text,
    m.message_length,
    m.has_media,
    m.image_path,
    m.views,
    m.forwards

from messages m
left join channels c on m.channel_name = c.channel_name
left join dates    d on m.message_date::date = d.date_day
