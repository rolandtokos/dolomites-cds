-- ============================================================
-- DOLOMITES WEATHER
-- ERA5 historikus klimatologiai referenciak
--
-- Train:      1985-1994
-- Validation: 1995-2004
-- Test:       2005-2014
--
-- A napi atlaghomersekletekbol szarmaztatott
-- eves atlagokat a napok szamaval sulyozzuk.
--
-- Elvart eredmeny: 3 * 50 = 150 rekord.
-- ============================================================

WITH historical AS (
    SELECT
        CASE
            WHEN year BETWEEN 1985 AND 1994
                THEN 'train'
            WHEN year BETWEEN 1995 AND 2004
                THEN 'validation'
            WHEN year BETWEEN 2005 AND 2014
                THEN 'test'
        END AS period_type,

        year,

        FORMAT(
            '%.6f|%.6f',
            latitude,
            longitude
        ) AS grid_id,

        latitude,
        longitude,
        days_present,
        mean_temp_c

    FROM
        `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_annual_grid_1976_2025`

    WHERE
        year BETWEEN 1985 AND 2014
)

SELECT
    period_type,
    grid_id,

    MIN(latitude) AS latitude,
    MIN(longitude) AS longitude,

    COUNT(DISTINCT year) AS years_present,
    SUM(days_present) AS days_present,

    SAFE_DIVIDE(
        SUM(mean_temp_c * days_present),
        SUM(days_present)
    ) AS era5_mean_temp_c

FROM historical

GROUP BY
    period_type,
    grid_id

ORDER BY
    period_type,
    grid_id;