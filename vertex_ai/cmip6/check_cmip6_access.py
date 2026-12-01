
# ============================================================
# DOLOMITES WEATHER
# CMIP6 adatok elerhetosegenek ellenorzese
#
# Adatforras:
#   NASA/GDDP-CMIP6
#
# Ellenorzott idoszakok:
#   2010: historikus referencia
#   2027: SSP2-4.5 es SSP5-8.5
#   2031: SSP2-4.5 es SSP5-8.5
#
# Ez a program nem indit exportot vagy tanitast.
# ============================================================

import ee

PROJECT_ID = "dolomites-weather-thesis-2026"
DATASET_ID = "NASA/GDDP-CMIP6"

# A Dolomitok teruleten beluli ellenorzo pont.
LATITUDE = 46.25
LONGITUDE = 11.75


def check_period(collection, year, scenario):
    """CMIP6 adatlefedettseg ellenorzese egy napra."""

    start_date = f"{year}-07-01"
    end_date = f"{year}-07-02"

    subset = (
        collection
        .filterDate(start_date, end_date)
        .filter(ee.Filter.eq("scenario", scenario))
        .select("tas")
    )

    image_count = subset.size().getInfo()

    print()
    print("=" * 60)
    print(f"Ev: {year}")
    print(f"Forgatokonyv: {scenario}")
    print(f"Kepek szama: {image_count}")

    if image_count == 0:
        print("HIBA: Nem talalhato CMIP6-adat.")
        return set()

    models = (
        subset
        .aggregate_array("model")
        .distinct()
        .sort()
        .getInfo()
    )

    print(f"Klimamodellek szama: {len(models)}")
    print("Modellek:", ", ".join(models))

    # Egy valodi homersekleti pixel ellenorzese.
    point = ee.Geometry.Point([
        LONGITUDE,
        LATITUDE,
    ])

    first_image = ee.Image(subset.first())

    sample = first_image.reduceRegion(
        reducer=ee.Reducer.first(),
        geometry=point,
        scale=27830,
        maxPixels=1000,
    ).getInfo()

    temperature_kelvin = sample.get("tas")

    if temperature_kelvin is not None:
        temperature_celsius = (
            temperature_kelvin - 273.15
        )

        print(
            "Mintahomerseklet:",
            f"{temperature_celsius:.2f} C",
        )

    else:
        print("FIGYELEM: A mintapontban nincs adat.")

    return set(models)


def main():
    print("=" * 60)
    print("DOLOMITES WEATHER - CMIP6 CHECK")
    print("=" * 60)

    ee.Initialize(project=PROJECT_ID)

    collection = ee.ImageCollection(DATASET_ID)

    print(f"Earth Engine projekt: {PROJECT_ID}")
    print(f"CMIP6 dataset: {DATASET_ID}")

    historical_models = check_period(
        collection,
        2010,
        "historical",
    )

    models_2027_245 = check_period(
        collection,
        2027,
        "ssp245",
    )

    models_2031_245 = check_period(
        collection,
        2031,
        "ssp245",
    )

    models_2027_585 = check_period(
        collection,
        2027,
        "ssp585",
    )

    models_2031_585 = check_period(
        collection,
        2031,
        "ssp585",
    )

    # Csak a mindket forgatokonyvben es a
    # historikus idoszakban is elerheto
    # modelleket tekintjuk kozos jelolteknek.
    common_models = (
        historical_models
        & models_2027_245
        & models_2031_245
        & models_2027_585
        & models_2031_585
    )

    print()
    print("=" * 60)
    print(
        "Kozosen elerheto modellek:",
        len(common_models),
    )

    print(
        "Modellek:",
        ", ".join(sorted(common_models)),
    )

    if not common_models:
        raise RuntimeError(
            "Nincs kozos historikus es jovobeli modell."
        )

    print("CMIP6 HOZZAFERES: PASS")
    print("=" * 60)


if __name__ == "__main__":
    main()
