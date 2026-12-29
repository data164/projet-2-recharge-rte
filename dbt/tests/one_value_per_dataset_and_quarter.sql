select dataset, slot_utc
from {{ ref('stg_eco2mix') }}
group by dataset, slot_utc
having count(*) > 1
