with source as (

    select * from {{ source('raw', 'telegram_messages') }}

),

cleaned as (

    select
        message_id,
        channel_name,
        message_date::timestamp                as message_date,
        trim(message_text)                      as message_text,
        length(trim(coalesce(message_text, '')))   as message_length,
        coalesce(has_media, false)               as has_media,
        image_path,
        coalesce(views, 0)                       as views,
        coalesce(forwards, 0)                    as forwards,
        loaded_at

    from source
    where message_id is not null
      and channel_name is not null

)

select * from cleaned
