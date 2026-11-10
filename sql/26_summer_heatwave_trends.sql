-- ============================================================
-- DOLOMITOK ERA5 – NYARI HOHULLAMSZERU IDOSZAKOK
-- ============================================================
--
-- Idoszak: 1976-2025
-- Referencia: 1991-2020
--
-- Saját hőhullámindex definíció:
--   Legalább 3 egymást követő nyári nap,
--   amikor a napi Tmax meghaladja az adott
--   rácspont és naptári hónap 95. percentilisét.
--
-- Vizsgált hónapok: június, július, augusztus.
--
-- Minden rácspontot önállóan értékelünk.
-- Az eredmények 50 rácspont egyszerű átlagai.
--
-- A lekérdezés csak olvas, nem módosít adatokat.
-- ============================================================

WITH reference_thresholds AS (

    SELECT DISTINCT
        latitude,
        longitude,
        EXTRACT(MONTH FROM date) AS calendar_month,

        PERCENTILE_CONT(
            max_temp_c,
            0.95
        ) OVER (
            PARTITION BY
                CAST(latitude AS STRING),
                CAST(longitude AS STRING),
                EXTRACT(MONTH FROM date)
        ) AS p95_max_temp_c

    FROM
        `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_grid_1976_2025`

    WHERE
        date >= DATE '1991-01-01'
        AND date < DATE '2021-01-01'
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

        d.max_temp_c > t.p95_max_temp_c
            AS is_extreme_hot_day

    FROM
        `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_grid_1976_2025` AS d

    INNER JOIN reference_thresholds AS t
        ON d.latitude = t.latitude
        AND d.longitude = t.longitude
        AND EXTRACT(MONTH FROM d.date)
            = t.calendar_month

    WHERE
        EXTRACT(MONTH FROM d.date) IN (6, 7, 8)
),

hot_days AS (

    SELECT
        grid_id,
        date

    FROM summer_days

    WHERE is_extreme_hot_day
),

numbered_days AS (

    SELECT
        grid_id,
        date,

        -- Az egymást követő napok azonos csoportba
        -- kerülnek, mert a dátum és a sorszám
        -- különbsége állandó marad.

        DATE_DIFF(
            date,
            DATE '1970-01-01',
            DAY
        )
        -
        ROW_NUMBER() OVER (
            PARTITION BY grid_id
            ORDER BY date
        ) AS streak_id

    FROM hot_days
),

heatwave_events AS (

    SELECT
        grid_id,

        EXTRACT(
            YEAR FROM MIN(date)
        ) AS year,

        MIN(date) AS start_date,

        MAX(date) AS end_date,

        COUNT(*) AS duration_days

    FROM numbered_days

    GROUP BY
        grid_id,
        streak_id

    HAVING COUNT(*) >= 3
),

grid_years AS (

    SELECT
        year,
        grid_id,

        COUNT(*) AS summer_days_present

    FROM summer_days

    GROUP BY
        year,
        grid_id
),

annual_grid AS (

    SELECT
        g.year,
        g.grid_id,
        g.summer_days_present,

        COUNT(e.duration_days)
            AS heatwave_events,

        COALESCE(
            SUM(e.duration_days),
            0
        ) AS heatwave_days,

        COALESCE(
            MAX(e.duration_days),
            0
        ) AS longest_heatwave_days

    FROM grid_years AS g

    LEFT JOIN heatwave_events AS e
        ON g.year = e.year
        AND g.grid_id = e.grid_id

    GROUP BY
        g.year,
        g.grid_id,
        g.summer_days_present
),

annual_regional AS (

    SELECT
        year,

        COUNT(*) AS grid_points,

        SUM(summer_days_present)
            AS source_summer_records,

        AVG(heatwave_events)
            AS mean_events_per_grid,

        AVG(heatwave_days)
            AS mean_heatwave_days_per_grid,

        MAX(longest_heatwave_days)
            AS longest_event_any_grid

    FROM annual_grid

    GROUP BY year
)

SELECT
    COUNT(*) AS years,

    MIN(grid_points) AS min_grid_points,

    SUM(source_summer_records)
        AS source_summer_records,

    ROUND(
        AVG(IF(
            year BETWEEN 1976 AND 1985,
            mean_events_per_grid,
            NULL
        )),
        3
    ) AS events_1976_1985,

    ROUND(
        AVG(IF(
            year BETWEEN 2016 AND 2025,
            mean_events_per_grid,
            NULL
        )),
        3
    ) AS events_2016_2025,

    ROUND(
        10 * SAFE_DIVIDE(
            COVAR_SAMP(
                CAST(year AS FLOAT64),
                mean_events_per_grid
            ),
            VAR_SAMP(CAST(year AS FLOAT64))
        ),
        4
    ) AS event_trend_per_decade,

    ROUND(
        AVG(IF(
            year BETWEEN 1976 AND 1985,
            mean_heatwave_days_per_grid,
            NULL
        )),
        2
    ) AS heatwave_days_1976_1985,

    ROUND(
        AVG(IF(
            year BETWEEN 2016 AND 2025,
            mean_heatwave_days_per_grid,
            NULL
        )),
        2
    ) AS heatwave_days_2016_2025,

    ROUND(
        10 * SAFE_DIVIDE(
            COVAR_SAMP(
                CAST(year AS FLOAT64),
                mean_heatwave_days_per_grid
            ),
            VAR_SAMP(CAST(year AS FLOAT64))
        ),
        3
    ) AS heatwave_day_trend_per_decade,

    MAX(longest_event_any_grid)
        AS longest_heatwave_days,

    COUNTIF(
        grid_points != 50
        OR source_summer_records != 4600
    ) AS incomplete_years

FROM annual_regional;