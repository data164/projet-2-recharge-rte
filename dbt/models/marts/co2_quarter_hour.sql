-- The CO2 of each quarter-hour, from the most reliable figures available.
-- Order: final, then consolidated, then real time.
--
-- Final and consolidated figures give the CO2 only every 30 minutes. Rule: the value of 10:00 is used for
-- 10:00 and 10:15. It is not an average with 10:30, so nothing is invented. A missing value stays missing.

with filled as (

    select
        quarter.slot_utc,
        quarter.local_date,
        quarter.local_time,
        quarter.nature,
        quarter.priority,
        coalesce(quarter.co2_g_per_kwh, half_hour.co2_g_per_kwh) as co2_g_per_kwh,
        quarter.co2_g_per_kwh is null as is_repeated
    from {{ ref('stg_eco2mix') }} as quarter
    left join {{ ref('stg_eco2mix') }} as half_hour
        on
            quarter.dataset = half_hour.dataset
            and quarter.half_hour_utc = half_hour.slot_utc
            and quarter.priority < 3 -- real-time figures have a value every 15 minutes: a hole is a real hole

),

ranked as (

    select
        *,
        row_number() over (partition by slot_utc order by priority) as choice
    from filled
    where co2_g_per_kwh is not null

)

select
    slot_utc,
    local_date,
    local_time,
    nature,
    is_repeated,
    co2_g_per_kwh
from ranked
where choice = 1
