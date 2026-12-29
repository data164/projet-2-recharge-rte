-- One row per night and per case: the energy, and the CO2 really emitted.
-- A night is complete only if the real CO2 of its whole duration is known. No missing value is replaced.

with nights as (

    select
        slots.night,
        count(*) as slots_expected,
        count(co2.co2_g_per_kwh) as slots_known
    from {{ source('planning', 'night_slots') }} as slots
    left join {{ ref('co2_quarter_hour') }} as co2 on slots.slot_utc = co2.slot_utc
    group by slots.night

),

cars as (

    select
        schedule.night,
        schedule.scenario,
        schedule.car_id,
        count(*) as slots_charged,
        sum(schedule.energy_kwh) as energy_kwh,
        sum(schedule.energy_kwh * co2.co2_g_per_kwh) as co2_g
    from {{ source('planning', 'schedule') }} as schedule
    left join {{ ref('co2_quarter_hour') }} as co2 on schedule.slot_utc = co2.slot_utc
    group by schedule.night, schedule.scenario, schedule.car_id

)

select
    cars.night,
    published.mode,
    cars.scenario,
    nights.slots_known = nights.slots_expected as is_complete,
    count(*) as cars,
    sum(case when cars.slots_charged >= sessions.slots_needed then 1 else 0 end) as cars_ready,
    sum(cars.energy_kwh) as energy_kwh,
    -- Divided as a float: PostgreSQL and Athena do not round decimal divisions the same way
    cast(sum(cars.co2_g) as {{ double() }}) / 1000 as co2_kg
from cars
inner join {{ source('planning', 'sessions') }} as sessions
    on cars.night = sessions.night and cars.car_id = sessions.car_id
inner join {{ source('planning', 'published_nights') }} as published on cars.night = published.night
inner join nights on cars.night = nights.night
group by cars.night, published.mode, cars.scenario, nights.slots_known, nights.slots_expected
