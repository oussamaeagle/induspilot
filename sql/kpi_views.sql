-- IndusPilot : vues KPI consommées par le tableau de bord (et réutilisables dans Power BI).

DROP VIEW IF EXISTS v_kpi_global;
CREATE VIEW v_kpi_global AS
SELECT
    COUNT(*)                                        AS n_cycles,
    SUM(machine_failure)                            AS n_failures,
    ROUND(100.0 * AVG(machine_failure), 2)          AS failure_rate_pct,
    ROUND(AVG(tool_wear_min), 1)                    AS avg_tool_wear_min,
    ROUND(AVG(torque_nm * rot_speed_rpm * 2 * 3.14159265 / 60), 0) AS avg_power_w
FROM fact_cycle;

DROP VIEW IF EXISTS v_kpi_by_quality;
CREATE VIEW v_kpi_by_quality AS
SELECT
    q.quality_code,
    q.quality_label,
    COUNT(*)                               AS n_cycles,
    SUM(c.machine_failure)                 AS n_failures,
    ROUND(100.0 * AVG(c.machine_failure), 2) AS failure_rate_pct
FROM fact_cycle c
JOIN dim_quality q USING (quality_code)
GROUP BY q.quality_code, q.quality_label
ORDER BY failure_rate_pct DESC;

DROP VIEW IF EXISTS v_failure_modes;
CREATE VIEW v_failure_modes AS
SELECT
    m.mode_code,
    m.mode_label,
    COUNT(e.udi)                                                AS n_events,
    ROUND(100.0 * COUNT(e.udi) / (SELECT COUNT(*) FROM fact_failure_event), 1) AS share_pct
FROM dim_failure_mode m
LEFT JOIN fact_failure_event e USING (mode_code)
GROUP BY m.mode_code, m.mode_label
ORDER BY n_events DESC;

DROP VIEW IF EXISTS v_kpi_by_lot;
CREATE VIEW v_kpi_by_lot AS
SELECT
    lot,
    COUNT(*)                                   AS n_cycles,
    SUM(machine_failure)                       AS n_failures,
    ROUND(100.0 * AVG(machine_failure), 2)     AS failure_rate_pct,
    ROUND(AVG(process_temp_k - air_temp_k), 2) AS avg_delta_temp_k
FROM fact_cycle
GROUP BY lot
ORDER BY lot;

-- Taux de panne par tranche d'usure outil (30 min) : met en évidence la zone de remplacement.
DROP VIEW IF EXISTS v_failure_by_wear;
CREATE VIEW v_failure_by_wear AS
SELECT
    (tool_wear_min / 30) * 30                  AS wear_bin_start_min,
    COUNT(*)                                   AS n_cycles,
    SUM(machine_failure)                       AS n_failures,
    ROUND(100.0 * AVG(machine_failure), 2)     AS failure_rate_pct
FROM fact_cycle
GROUP BY wear_bin_start_min
ORDER BY wear_bin_start_min;

-- Cycles « à surveiller » : conditions proches des seuils physiques des modes de panne.
DROP VIEW IF EXISTS v_watchlist;
CREATE VIEW v_watchlist AS
SELECT
    udi, product_id, quality_code, tool_wear_min, torque_nm, rot_speed_rpm,
    ROUND(process_temp_k - air_temp_k, 2)                       AS delta_temp_k,
    ROUND(torque_nm * rot_speed_rpm * 2 * 3.14159265 / 60, 0)   AS power_w,
    tool_wear_min * torque_nm                                   AS strain_min_nm,
    machine_failure
FROM fact_cycle
WHERE tool_wear_min >= 200
   OR (process_temp_k - air_temp_k < 8.6 AND rot_speed_rpm < 1380)
   OR torque_nm * rot_speed_rpm * 2 * 3.14159265 / 60 NOT BETWEEN 3500 AND 9000;
