-- ============================================================
-- DOLOMITOK ERA5 – NYÁRI HŐHULLÁMOK ÉVES IDŐSORA
-- ============================================================
--
-- Időszak: 1976–2025
-- Referencia: 1991–2020
--
-- Definíció:
-- Legalább három egymást követő június–augusztusi nap,
-- amikor a napi Tmax meghaladja az adott rácspont
-- és naptári hónap referencia-időszaki 95. percentilisét.
--
-- Kimenet: 50 év, évente egy rekord.
-- A rácspontok azonos súlyt kapnak.
-- ============================================================

WITH thresholds AS (
    SELECT DISTINCT
        latitude,
        longitude,
        EXTRACT(MONTH FROM date) AS calendar_month,

        PERCENTILE_CONT(
            max_temp_c, 0.95
        ) OVER (
            PARTITION BY
                CAST(latitude AS STRING),
                CAST(longitude AS STRING),
                EXTRACT(MONTH FROM date)
        ) AS threshold_c

    FROM
        `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_grid_1976_2025`

    WHERE date BETWEEN DATE '1991-01-01' AND DATE '2020-12-31'
      AND EXTRACT(MONTH FROM date) IN (6, 7, 8)
),

summer_days AS (
    SELECT
        d.date,
        EXTRACT(YEAR FROM d.date) AS year,

        CONCAT(
            CAST(d.latitude AS STRING),
            '|',
            CAST(d.longitude AS STRING)
        ) AS grid_id,

        d.max_temp_c > t.threshold_c AS is_extreme_hot

    FROM
        `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_grid_1976_2025` AS d

    JOIN thresholds AS t
      ON d.latitude = t.latitude
     AND d.longitude = t.longitude
     AND EXTRACT(MONTH FROM d.date) = t.calendar_month

    WHERE EXTRACT(MONTH FROM d.date) IN (6, 7, 8)
),

hot_days AS (
    SELECT grid_id, date
    FROM summer_days
    WHERE is_extreme_hot
),

numbered_days AS (
    SELECT
        grid_id,
        date,

        DATE_DIFF(date, DATE '1970-01-01', DAY)
        - ROW_NUMBER() OVER (
            PARTITION BY grid_id
            ORDER BY date
        ) AS streak_id

    FROM hot_days
),

heatwave_events AS (
    SELECT
        grid_id,
        EXTRACT(YEAR FROM MIN(date)) AS year,
        COUNT(*) AS duration_days

    FROM numbered_days

    GROUP BY grid_id, streak_id
    HAVING COUNT(*) >= 3
),

grid_years AS (
    SELECT
        year,
        grid_id,
        COUNT(*) AS summer_days_present

    FROM summer_days
    GROUP BY year, grid_id
),

annual_grid AS (
    SELECT
        g.year,
        g.grid_id,
        g.summer_days_present,

        COUNT(e.duration_days) AS heatwave_events,

        COALESCE(
            SUM(e.duration_days), 0
        ) AS heatwave_days,

        COALESCE(
            MAX(e.duration_days), 0
        ) AS longest_event_days

    FROM grid_years AS g

    LEFT JOIN heatwave_events AS e
      ON g.year = e.year
     AND g.grid_id = e.grid_id

    GROUP BY
        g.year, g.grid_id, g.summer_days_present
)

SELECT
    year,
    COUNT(*) AS grid_points,
    SUM(summer_days_present) AS source_summer_records,

    AVG(heatwave_events) AS mean_events_per_grid,
    AVG(heatwave_days) AS mean_heatwave_days_per_grid,

    MAX(longest_event_days) AS longest_event_any_grid

FROM annual_grid
GROUP BY year
ORDER BY year;