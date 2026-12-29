-- One row per complete night: our plan against the immediate charge, and against the best plan possible.
-- Bad nights stay here, with a negative saving.

with compared as (

    select
        night,
        mode,
        max(energy_kwh) as energy_kwh,
        max(case when scenario = 'immediate' then co2_kg end) as immediate_kg,
        max(case when scenario = 'planned' then co2_kg end) as planned_kg,
        max(case when scenario = 'perfect' then co2_kg end) as perfect_kg,
        min(case when scenario = 'planned' then cars_ready end) as cars_ready
    from {{ ref('night_scenario') }}
    where is_complete
    group by night, mode
    having count(*) = 3

)

select
    night,
    mode,
    energy_kwh,
    immediate_kg,
    planned_kg,
    perfect_kg,
    immediate_kg - planned_kg as saved_kg,
    100 * (immediate_kg - planned_kg) / immediate_kg as saved_percent,
    immediate_kg - perfect_kg as best_saving_kg,
    100 * (immediate_kg - perfect_kg) / immediate_kg as best_saving_percent,
    planned_kg > immediate_kg as is_worse,
    cars_ready
from compared
