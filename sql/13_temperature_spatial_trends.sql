-- ERA5 - Homersekleti trendek mind az 50 racsponton
-- Idoszak: 1976-2025
-- Mertekegyseg: Celsius-fok / evtized

SELECT
    latitude,
    longitude,
    COUNT(*) AS years,

    10 * SAFE_DIVIDE(
        COVAR_SAMP(
            CAST(year AS FLOAT64),
            mean_temp_c
        ),
        VAR_SAMP(CAST(year AS FLOAT64))
    ) AS trend_c_per_decade,

    POW(
        CORR(
            CAST(year AS FLOAT64),
            mean_temp_c
        ),
        2
    ) AS r_squared

FROM
    `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_annual_grid_1976_2025`

WHERE
    year BETWEEN 1976 AND 2025

GROUP BY
    latitude,
    longitude

ORDER BY
    latitude,
    longitude;