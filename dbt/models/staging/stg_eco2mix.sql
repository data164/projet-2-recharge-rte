-- One row per dataset and per quarter-hour: the last version received.

with latest_file as (

    -- The file name starts with the UTC day and ends with the time of the request
    select
        dataset,
        cast(slot_utc as date) as utc_date,
        max(source_file) as source_file
    from {{ source('raw', 'eco2mix') }}
    group by dataset, cast(slot_utc as date)

)

select
    eco2mix.dataset,
    case eco2mix.nature
        when 'Données définitives' then 1
        when 'Données consolidées' then 2
        when 'Données temps réel' then 3
    end as priority,
    eco2mix.nature,
    eco2mix.slot_utc,
    eco2mix.half_hour_utc,
    eco2mix.local_date,
    eco2mix.local_time,
    eco2mix.co2_g_per_kwh
from {{ source('raw', 'eco2mix') }} as eco2mix
inner join latest_file on eco2mix.source_file = latest_file.source_file
-- In March, RTE also publishes the hour that does not exist (02:00 to 02:45), with the UTC time of the next one.
-- We keep the row whose written time is the real Paris time
where eco2mix.rte_time = eco2mix.local_time
