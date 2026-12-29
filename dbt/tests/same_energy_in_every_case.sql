-- Otherwise the comparison would be unfair: charging less also emits less
select night
from {{ ref('night_scenario') }}
group by night
having min(energy_kwh) <> max(energy_kwh)
