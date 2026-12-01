
-- ============================================================
-- DOLOMITES WEATHER
-- T+3 TRAINING VIEW - ADATMINŐSÉG-ELLENŐRZÉS
--
-- Vizsgálatok:
-- 1. Train / validation / test rekordszámok
-- 2. Időszakok kezdete és vége
-- 3. Földrajzi rácspontok száma
-- 4. Hiányzó célváltozók
-- 5. Duplikált dátum-grid_id párok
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
      date IS NULL
      OR grid_id IS NULL
    ) AS hianyzo_azonosito,

    COUNT(*) - COUNT(
      DISTINCT CONCAT(
        CAST(date AS STRING),
        '|',
        grid_id
      )
    ) AS duplikalt_rekordok

  FROM
    `dolomites-weather-thesis-2026.weather_dolomites.ml_era5_t3_training_view`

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
  duplikalt_rekordok,

  CASE
    WHEN racspontok = 50
      AND hianyzo_target = 0
      AND hianyzo_azonosito = 0
      AND duplikalt_rekordok = 0
      AND (
        (data_split = 'train'
          AND rekordok = 728700
          AND elso_datum = DATE '1976-01-30'
          AND utolso_datum = DATE '2015-12-24')

        OR

        (data_split = 'validation'
          AND rekordok = 91000
          AND elso_datum = DATE '2016-01-01'
          AND utolso_datum = DATE '2020-12-24')

        OR

        (data_split = 'test'
          AND rekordok = 90950
          AND elso_datum = DATE '2021-01-01'
          AND utolso_datum = DATE '2025-12-24')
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
