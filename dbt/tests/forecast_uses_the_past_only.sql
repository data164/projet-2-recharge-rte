-- 14 days before, so 14 values. 15 is possible after the change to winter time, when one hour exists twice.
-- More would mean that the forecast reads figures measured after the publication
select night, slot_utc, days_used
from {{ ref('co2_forecast') }}
where days_used > 15
