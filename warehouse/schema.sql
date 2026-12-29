-- Every column named *_utc is in UTC, without time zone
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS planning;

CREATE TABLE IF NOT EXISTS raw.loaded_files (
    source_file text PRIMARY KEY,
    loaded_at timestamptz NOT NULL DEFAULT now()
);

-- Every version of every day. dbt chooses which one to use
CREATE TABLE IF NOT EXISTS raw.eco2mix (
    source_file text NOT NULL,
    dataset text NOT NULL,
    nature text NOT NULL,
    slot_utc timestamp NOT NULL,
    half_hour_utc timestamp NOT NULL,
    local_date date NOT NULL, -- Paris date and time, computed from slot_utc
    local_time text NOT NULL,
    rte_time text NOT NULL,   -- time written by RTE. Differs from local_time when the clocks change
    co2_g_per_kwh integer,
    consumption_mw integer
);

-- One row per quarter-hour of each night
CREATE TABLE IF NOT EXISTS planning.night_slots (
    night date NOT NULL, -- date of the evening
    slot_utc timestamp NOT NULL,
    local_date date NOT NULL,
    local_time text NOT NULL,
    lookback_from date NOT NULL,
    cutoff_utc timestamp NOT NULL, -- the plan may only use what was measured before
    PRIMARY KEY (night, slot_utc)
);

-- Simulated: when each car is plugged in, when it leaves, what it needs
CREATE TABLE IF NOT EXISTS planning.sessions (
    night date NOT NULL,
    car_id text NOT NULL,
    arrival_utc timestamp NOT NULL,
    departure_utc timestamp NOT NULL,
    slots_needed integer NOT NULL,
    energy_kwh numeric(6, 2) NOT NULL,
    PRIMARY KEY (night, car_id)
);

CREATE TABLE IF NOT EXISTS planning.published_nights (
    night date PRIMARY KEY,
    mode text NOT NULL CHECK (mode IN ('live', 'replay')),
    published_at timestamptz NOT NULL DEFAULT now(),
    co2_fingerprint text -- real CO2 used for the best plan. Tells whether RTE has corrected it since
);

CREATE TABLE IF NOT EXISTS planning.schedule (
    night date NOT NULL,
    scenario text NOT NULL CHECK (scenario IN ('immediate', 'planned', 'perfect')),
    car_id text NOT NULL,
    slot_utc timestamp NOT NULL,
    energy_kwh numeric(6, 2) NOT NULL,
    PRIMARY KEY (night, scenario, car_id, slot_utc)
);
