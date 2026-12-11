-- IndusPilot : modèle en étoile (SQLite) pour le jeu de données AI4I 2020.
-- Une ligne de fact_cycle = un cycle de production mesuré sur une machine.

DROP TABLE IF EXISTS fact_failure_event;
DROP TABLE IF EXISTS fact_cycle;
DROP TABLE IF EXISTS dim_quality;
DROP TABLE IF EXISTS dim_failure_mode;

CREATE TABLE dim_quality (
    quality_code   TEXT PRIMARY KEY,          -- L / M / H
    quality_label  TEXT NOT NULL,             -- Basse / Moyenne / Haute
    share_expected REAL NOT NULL              -- part attendue dans la production (50 / 30 / 20 %)
);

CREATE TABLE dim_failure_mode (
    mode_code  TEXT PRIMARY KEY,              -- TWF, HDF, PWF, OSF, RNF
    mode_label TEXT NOT NULL,
    cause      TEXT NOT NULL
);

CREATE TABLE fact_cycle (
    udi              INTEGER PRIMARY KEY,     -- identifiant séquentiel du cycle
    product_id       TEXT NOT NULL,
    quality_code     TEXT NOT NULL REFERENCES dim_quality(quality_code),
    lot              INTEGER NOT NULL,        -- lot de 500 cycles consécutifs (dérivé de udi)
    air_temp_k       REAL NOT NULL,
    process_temp_k   REAL NOT NULL,
    rot_speed_rpm    INTEGER NOT NULL,
    torque_nm        REAL NOT NULL,
    tool_wear_min    INTEGER NOT NULL,
    machine_failure  INTEGER NOT NULL CHECK (machine_failure IN (0, 1)),
    twf INTEGER NOT NULL, hdf INTEGER NOT NULL, pwf INTEGER NOT NULL,
    osf INTEGER NOT NULL, rnf INTEGER NOT NULL
);

-- Format long : une ligne par mode de panne déclenché (un cycle peut en avoir plusieurs).
CREATE TABLE fact_failure_event (
    udi       INTEGER NOT NULL REFERENCES fact_cycle(udi),
    mode_code TEXT    NOT NULL REFERENCES dim_failure_mode(mode_code),
    PRIMARY KEY (udi, mode_code)
);

CREATE INDEX ix_cycle_quality ON fact_cycle(quality_code);
CREATE INDEX ix_cycle_lot     ON fact_cycle(lot);
