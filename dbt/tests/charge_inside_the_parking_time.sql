select schedule.night, schedule.scenario, schedule.car_id, schedule.slot_utc
from {{ source('planning', 'schedule') }} as schedule
inner join {{ source('planning', 'sessions') }} as sessions
    on schedule.night = sessions.night and schedule.car_id = sessions.car_id
where
    schedule.slot_utc < sessions.arrival_utc
    or {{ dbt.dateadd('minute', 15, 'schedule.slot_utc') }} > sessions.departure_utc
