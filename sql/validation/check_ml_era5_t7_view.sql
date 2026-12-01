
-- ============================================================
-- DOLOMITES WEATHER
-- T+7 TRAINING VIEW - ADATMINOSEG-ELLENORZES
--
-- Vizsgalatok:
-- 1. Train / validation / test rekordszamok
-- 2. Idoszakok kezdete es vege
-- 3. Foldrajzi racspontok szama
-- 4. Hianyzo celvaltozok es feature-ok
-- 5. Duplikalt datum-grid_id parok
-- 6. Hetnapos celvaltozo idobeli hatarai
-- ============================================================

WITH ellenorzes AS (
  SELECT
    data_split,

    COUNT(*) AS rekordok,

    MIN(date) AS elso_datum,
    MAX(date) AS utolso_datum,

    COUNT(DISTINCT grid_id) AS racspontok,

    COUNTIF(
      target_temp_c IS NULL
    ) AS hianyzo_target,

    COUNTIF(
      date IS NULL OR grid_id IS NULL
    ) AS hianyzo_azonosito,

    COUNTIF(
      latitude IS NULL
      OR longitude IS NULL
      OR avg_temp_c IS NULL
      OR min_temp_c IS NULL
      OR max_temp_c IS NULL
      OR daily_precipitation_mm IS NULL
      OR avg_wind_speed_10m IS NULL
      OR avg_surface_pressure_pa IS NULL
      OR temp_lag_1 IS NULL
      OR temp_lag_3 IS NULL
      OR temp_lag_7 IS NULL
      OR temp_lag_29 IS NULL
      OR precip_lag_1 IS NULL
      OR precip_lag_7 IS NULL
      OR wind_lag_1 IS NULL
      OR temp_mean_7d IS NULL
      OR temp_mean_30d IS NULL
      OR precip_sum_7d IS NULL
      OR day_of_year_sin IS NULL
      OR day_of_year_cos IS NULL
      OR year IS NULL
    ) AS hianyzo_feature_rekordok,

    COUNT(*) - COUNT(
      DISTINCT CONCAT(
        CAST(date AS STRING),
        '|',
        grid_id
      )
    ) AS duplikalt_rekordok

  FROM
    `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_t7_training_view`

  GROUP BY
    data_split
)

SELECT
  data_split,
  rekordok,
  elso_datum,
  utolso_datum,
  racspontok,
  hianyzo_target,
  hianyzo_azonosito,
  hianyzo_feature_rekordok,
  duplikalt_rekordok,

  CASE
    WHEN racspontok = 50
      AND hianyzo_target = 0
      AND hianyzo_azonosito = 0
      AND hianyzo_feature_rekordok = 0
      AND duplikalt_rekordok = 0

      AND (
        (
          data_split = 'train'
          AND rekordok = 728700
          AND elso_datum = DATE '1976-01-30'
          AND utolso_datum = DATE '2015-12-24'
          AND DATE_ADD(
            utolso_datum, INTERVAL 7 DAY
          ) <= DATE '2015-12-31'
        )

        OR

        (
          data_split = 'validation'
          AND rekordok = 91000
          AND elso_datum = DATE '2016-01-01'
          AND utolso_datum = DATE '2020-12-24'
          AND DATE_ADD(
            utolso_datum, INTERVAL 7 DAY
          ) <= DATE '2020-12-31'
        )

        OR

        (
          data_split = 'test'
          AND rekordok = 90950
          AND elso_datum = DATE '2021-01-01'
          AND utolso_datum = DATE '2025-12-24'
          AND DATE_ADD(
            utolso_datum, INTERVAL 7 DAY
          ) <= DATE '2025-12-31'
        )
      )

    THEN 'PASS'
    ELSE 'FAIL'
  END AS qc_status

FROM ellenorzes

ORDER BY
  CASE data_split
    WHEN 'train' THEN 1
    WHEN 'validation' THEN 2
    WHEN 'test' THEN 3
    ELSE 4
  END;
