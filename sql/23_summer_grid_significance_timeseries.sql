-- Dolomitok ERA5 – nyári hőmérséklet és csapadék
-- Rácspontonkénti éves adatsor a statisztikai vizsgálathoz.
--
-- Időszak: 1977–2025
-- 50 rácspont × 49 év = 2450 rekord.
--
-- Hőmérséklet: napokkal súlyozott nyári átlag.
-- Csapadék: június, július és augusztus összege.
--
-- Kizárólag olvasási művelet.

SELECT
    EXTRACT(YEAR FROM month_start_date) AS year,
    latitude,
    longitude,

    SAFE_DIVIDE(
        SUM(mean_temp_c * days_present),
        SUM(days_present)
    ) AS summer_temp_c,

    SUM(total_precipitation_mm) AS summer_precip_mm

FROM
    `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_monthly_grid_1976_2025`

WHERE
    month_start_date >= DATE '1977-01-01'
    AND month_start_date < DATE '2026-01-01'
    AND EXTRACT(MONTH FROM month_start_date) IN (6, 7, 8)

GROUP BY
    year,
    latitude,
    longitude

HAVING
    COUNT(*) = 3

ORDER BY
    latitude,
    longitude,
    year;