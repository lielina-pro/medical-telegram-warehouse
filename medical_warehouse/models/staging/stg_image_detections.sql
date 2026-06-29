with source as (

    select * from {{ source('raw', 'image_detections') }}

),

cleaned as (

    select
        message_id,
        channel_name,
        image_path,
        detected_class,
        cast(confidence_score as numeric(5,4))  as confidence_score,
        image_category,
        loaded_at

    from source
    where message_id is not null

)

select * from cleaned
