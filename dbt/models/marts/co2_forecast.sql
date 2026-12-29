-- For each quarter-hour of a night: the average CO2 at the same Paris time, over the 14 days before.
-- Only what was measured before the publication of the plan is used.

select
    slots.night,
    slots.slot_utc,
    slots.local_time,
    avg(cast(co2.co2_g_per_kwh as {{ dbt.type_float() }})) as forecast_g_per_kwh,
    count(co2.co2_g_per_kwh) as days_used
from {{ source('planning', 'night_slots') }} as slots
left join {{ ref('co2_quarter_hour') }} as co2
    on
        slots.local_time = co2.local_time
        and co2.local_date >= slots.lookback_from
        and co2.slot_utc < slots.cutoff_utc
group by slots.night, slots.slot_utc, slots.local_time
