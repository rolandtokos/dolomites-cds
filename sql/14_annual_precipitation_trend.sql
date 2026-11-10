-- ============================================================
-- DOLOMITOK ERA5 – 50 EVES CSAPADEKTREND
-- ============================================================
--
-- Idoszak: 1976–2025
-- Forras: eves ERA5 Gold Grid
--
-- Minden racspontnal az eves csapadekosszeget hasznaljuk.
-- A terseg eves erteke az 50 racspont egyszeru atlaga.
--
-- Az eredmenyek mm/ev, mm/evtized mertekegysegben vannak.
-- A lekerdezes nem modositja az adatbazist.
-- ============================================================

WITH yearly AS (
    SELECT
        year,
        AVG(total_precipitation_mm) AS regional_precip_mm

    FROM
        `dolomites-weather-thesis-2026.weather_dolomites.gold_era5_annual_grid_1976_2025`

    GROUP BY
        year
)

SELECT
    COUNT(*) AS years,

    ROUND(
        MAX(IF(year = 1976, regional_precip_mm, NULL)),
        2
    ) AS precip_1976_mm,

    ROUND(
        MAX(IF(year = 2025, regional_precip_mm, NULL)),
        2
    ) AS precip_2025_mm,

    ROUND(
        AVG(IF(
            year BETWEEN 1976 AND 1985,
            regional_precip_mm,
            NULL
        )),
        2
    ) AS mean_1976_1985_mm,

    ROUND(
        AVG(IF(
            year BETWEEN 2016 AND 2025,
            regional_precip_mm,
            NULL
        )),
        2
    ) AS mean_2016_2025_mm,

    ROUND(
        AVG(IF(
            year BETWEEN 2016 AND 2025,
            regional_precip_mm,
            NULL
        ))
        -
        AVG(IF(
            year BETWEEN 1976 AND 1985,
            regional_precip_mm,
            NULL
        )),
        2
    ) AS decade_mean_difference_mm,

    ROUND(
        10 * SAFE_DIVIDE(
            COVAR_SAMP(
                CAST(year AS FLOAT64),
                regional_precip_mm
            ),
            VAR_SAMP(CAST(year AS FLOAT64))
        ),
        3
    ) AS trend_mm_per_decade,

    ROUND(
        POW(
            CORR(
                CAST(year AS FLOAT64),
                regional_precip_mm
            ),
            2
        ),
        4
    ) AS r_squared,

    ROUND(
        AVG(regional_precip_mm),
        2
    ) AS overall_mean_precip_mm

FROM yearly;