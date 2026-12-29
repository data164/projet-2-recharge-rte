-- The reference must be at least as good as the two other cases, every night
select night
from {{ ref('daily_savings') }}
where perfect_kg > least(planned_kg, immediate_kg)
