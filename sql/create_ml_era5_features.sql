
-- ============================================================
-- DOLOMITES WEATHER
-- Vertex AI - ML feature engineering
-- T+1, T+3 és T+7 napos hőmérséklet-előrejelzés
--
-- Forrás: ERA5, 1976–2025, 50 földrajzi rácspont
-- Kimenet: BigQuery ML-tanítóadatok
--
-- JAVÍTÁSOK:
-- 1. FLOAT64 koordináták helyett STRING grid_id.
-- 2. Napi helyett havi particionálás.
--    Ez elkerüli a BigQuery 4000 partíciós
--    korlátját egyetlen írási műveletnél.
-- ============================================================

CREATE OR REPLACE TABLE
  `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_daily_features`

-- 50 év = körülbelül 600 havi partíció.
PARTITION BY DATE_TRUNC(date, MONTH)

-- Rácspont szerinti fizikai klaszterezés.
CLUSTER BY grid_id

OPTIONS (
  description = 'ERA5 ML features - T+1 T+3 T+7, time-based splits'
)

AS

-- ============================================================
-- 1. ALAPADATOK ÉS RÁCSPONT-AZONOSÍTÓ
-- ============================================================

WITH base AS (
  SELECT
    date,

    -- Szöveges kulcs a földrajzi koordinátákból.
    -- A rácspontokat 8 tizedesjegy pontossággal
    -- különböztetjük meg.
    FORMAT(
      '%.8f|%.8f',
      latitude,
      longitude
    ) AS grid_id,

    latitude,
    longitude,

    avg_temp_c,
    min_temp_c,
    max_temp_c,
    daily_precipitation_mm,
    avg_wind_speed_10m,
    avg_surface_pressure_pa

  FROM
    `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_daily_grid_1976_2025`

  WHERE
    date BETWEEN DATE '1976-01-01'
             AND DATE '2025-12-31'
    AND hour_count = 24
),

-- ============================================================
-- 2. FEATURE ENGINEERING
-- ============================================================

features AS (
  SELECT
    *,

    -- Korábbi napok hőmérséklete.
    LAG(avg_temp_c, 1) OVER w AS temp_lag_1,
    LAG(avg_temp_c, 3) OVER w AS temp_lag_3,
    LAG(avg_temp_c, 7) OVER w AS temp_lag_7,

    -- A 30 napos előzmény vizsgálata.
    LAG(avg_temp_c, 29) OVER w AS temp_lag_29,

    -- Korábbi csapadék.
    LAG(daily_precipitation_mm, 1) OVER w
      AS precip_lag_1,

    LAG(daily_precipitation_mm, 7) OVER w
      AS precip_lag_7,

    -- Korábbi szélsebesség.
    LAG(avg_wind_speed_10m, 1) OVER w
      AS wind_lag_1,

    -- Az aktuális és a megelőző 6 nap.
    AVG(avg_temp_c) OVER (
      PARTITION BY grid_id
      ORDER BY date
      ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ) AS temp_mean_7d,

    -- Az aktuális és a megelőző 29 nap.
    AVG(avg_temp_c) OVER (
      PARTITION BY grid_id
      ORDER BY date
      ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
    ) AS temp_mean_30d,

    -- Hétnapos csapadékösszeg.
    SUM(daily_precipitation_mm) OVER (
      PARTITION BY grid_id
      ORDER BY date
      ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ) AS precip_sum_7d,

    -- Évszakosság ciklikus kódolása.
    SIN(
      2 * ACOS(-1)
      * EXTRACT(DAYOFYEAR FROM date) / 365.25
    ) AS day_of_year_sin,

    COS(
      2 * ACOS(-1)
      * EXTRACT(DAYOFYEAR FROM date) / 365.25
    ) AS day_of_year_cos,

    EXTRACT(YEAR FROM date) AS year,

    -- ========================================================
    -- CÉLVÁLTOZÓK
    -- Ezek nem kerülhetnek a modell bemenetei közé!
    -- ========================================================

    LEAD(avg_temp_c, 1) OVER w AS temp_t1_c,
    LEAD(avg_temp_c, 3) OVER w AS temp_t3_c,
    LEAD(avg_temp_c, 7) OVER w AS temp_t7_c

  FROM base

  WINDOW w AS (
    PARTITION BY grid_id
    ORDER BY date
  )
),

-- ============================================================
-- 3. IDŐALAPÚ ADATFELOSZTÁS
-- ============================================================

splits AS (
  SELECT
    *,

    CASE
      -- Tanítóhalmaz: 1976–2015.
      WHEN
        date >= DATE '1976-01-01'
        AND DATE_ADD(date, INTERVAL 7 DAY)
            <= DATE '2015-12-31'
      THEN 'train'

      -- Validáció: 2016–2020.
      WHEN
        date >= DATE '2016-01-01'
        AND DATE_ADD(date, INTERVAL 7 DAY)
            <= DATE '2020-12-31'
      THEN 'validation'

      -- Végső teszt: 2021–2025.
      WHEN
        date >= DATE '2021-01-01'
        AND DATE_ADD(date, INTERVAL 7 DAY)
            <= DATE '2025-12-31'
      THEN 'test'

      ELSE NULL
    END AS data_split

  FROM features
)

-- ============================================================
-- 4. VÉGLEGES ML-ADATKÉSZLET
-- ============================================================

SELECT *
FROM splits

WHERE
  data_split IS NOT NULL

  -- Teljes 30 napos előzmény szükséges.
  AND temp_lag_29 IS NOT NULL

  -- Mindhárom célváltozó szükséges.
  AND temp_t1_c IS NOT NULL
  AND temp_t3_c IS NOT NULL
  AND temp_t7_c IS NOT NULL

  -- A szükséges bemenetek nem lehetnek NULL-ok.
  AND avg_temp_c IS NOT NULL
  AND min_temp_c IS NOT NULL
  AND max_temp_c IS NOT NULL
  AND daily_precipitation_mm IS NOT NULL
  AND avg_wind_speed_10m IS NOT NULL
  AND avg_surface_pressure_pa IS NOT NULL;
