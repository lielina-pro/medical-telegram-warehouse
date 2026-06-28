with messages as (

    select * from {{ ref('stg_telegram_messages') }}

),

channel_agg as (

    select
        channel_name,
        min(message_date)                              as first_message_date,
        max(message_date)                               as last_message_date,
        count(*)                                         as total_messages,
        sum(case when has_media then 1 else 0 end)       as total_media_messages,
        sum(views)                                       as total_views,
        sum(forwards)                                    as total_forwards

    from messages
    group by channel_name

)

select
    row_number() over (order by channel_name)  as channel_key,
    channel_name,
    first_message_date,
    last_message_date,
    total_messages,
    total_media_messages,
    total_views,
    total_forwards

from channel_agg
