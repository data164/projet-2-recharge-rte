-- energy of 15 minutes x 4 = power. The limit is the one of config/charging.json
select night, scenario, slot_utc, sum(energy_kwh) * 4 as power_kw
from {{ source('planning', 'schedule') }}
group by night, scenario, slot_utc
having sum(energy_kwh) * 4 > 600
