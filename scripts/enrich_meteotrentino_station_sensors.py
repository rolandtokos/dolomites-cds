"""
MeteoTrentino állomásjelöltek kiegészítése szenzor-metaadatokkal
================================================================

Mit csinál ez a script?
-----------------------
A script a korábban létrehozott MeteoTrentino
állomásjelölt-listát kiegészíti a hivatalos
MeteoTrentino sensor API információival.

A MeteoTrentino sensoriStazioniGeoJson végpontja
állomásonként megadja, hogy az adott mérési helyen
milyen meteorológiai szenzorok állnak rendelkezésre.

A válasz struktúrája:

    {
        "dotazioneSensori": [
            {
                "staz": "T0010",
                "temperatura": "true",
                "precipitazione": "true",
                "vento": "true",
                "umidita": "true",
                "pressione": "true",
                "radiazione": "true",
                "neve": "false"
            },
            ...
        ]
    }

A script közvetlenül ezt a struktúrát dolgozza fel.

Minden állomáshoz meghatározza, hogy rendelkezésre áll-e:

- hőmérséklet,
- csapadék,
- szél,
- relatív páratartalom,
- légnyomás,
- sugárzás,
- hóadat.

Emellett feldolgozza az állomás korábban letöltött
működési kezdő- és záródátumát is.

Miért van erre szükség?
-----------------------
Az ERA5 validációhoz olyan meteorológiai állomásokat
szeretnénk kiválasztani, amelyeknél legalább a két
legfontosabb validációs változó rendelkezésre áll:

- hőmérséklet,
- csapadék.

A további változók, például a szél vagy légnyomás,
előnyt jelenthetnek, mert ezekből is rendelkezünk
ERA5-adatokkal.

Ez a script még NEM választja ki a végleges három
trentinói állomást.

A sensor-metaadat csak az első szűrés.

A következő lépésben külön megvizsgáljuk:

- a tényleges historikus adatsor hosszát,
- az adathiányt,
- a MeteoTrentino minőségi kódokat,
- az időbeli lefedettséget.

Csak ezek után készül el a végleges állomásranglista.

Hivatalos adatforrás:
MeteoTrentino Web Service
https://dati.meteotrentino.it/

Használt végpont:
sensoriStazioniGeoJson
"""

from pathlib import Path

import html
import json
import urllib.request
import xml.etree.ElementTree as ET

import pandas as pd


# ------------------------------------------------------------
# 1. INPUT ÉS OUTPUT FÁJLOK
# ------------------------------------------------------------

# A korábbi script által létrehozott MeteoTrentino
# állomásjelölt-lista.
#
# Ebben már szerepel:
# - az állomáskód,
# - az állomásnév,
# - koordináták,
# - magasság,
# - működési időszak,
# - magassági kategória,
# - legközelebbi ERA5-rácspont,
# - ERA5-távolság.
INPUT_FILE = Path(
    "data/processed/analytics/stations/"
    "meteotrentino_station_candidates.csv"
)


# A MeteoTrentino API eredeti válaszát változtatás nélkül
# eltároljuk a raw rétegben.
#
# Ez biztosítja a feldolgozás reprodukálhatóságát.
RAW_OUTPUT_DIR = Path(
    "data/raw/stations/meteotrentino"
)


RAW_SENSOR_FILE = (
    RAW_OUTPUT_DIR
    /
    "meteotrentino_station_sensors_raw.txt"
)


# A sensor API-ból közvetlenül létrehozott,
# állomásonként egy sort tartalmazó inventory.
SENSOR_INVENTORY_FILE = Path(
    "data/processed/analytics/stations/"
    "meteotrentino_station_sensor_inventory.csv"
)


# A teljes MeteoTrentino állomásjelölt-lista,
# sensor-információkkal kiegészítve.
ENRICHED_OUTPUT_FILE = Path(
    "data/processed/analytics/stations/"
    "meteotrentino_station_candidates_enriched.csv"
)


# ------------------------------------------------------------
# 2. METEOTRENTINO SENSOR API
# ------------------------------------------------------------

# A hivatalos MeteoTrentino sensor inventory végpont.
SENSOR_URL = (
    "https://dati.meteotrentino.it/"
    "service.asmx/sensoriStazioniGeoJson"
)


# ------------------------------------------------------------
# 3. ÁLLOMÁSJELÖLTEK BETÖLTÉSE
# ------------------------------------------------------------

def load_station_candidates() -> pd.DataFrame:
    """
    Beolvassa a korábban elkészített MeteoTrentino
    állomásjelölt-listát.

    Ellenőrzi, hogy minden olyan oszlop rendelkezésre áll-e,
    amely a további feldolgozáshoz szükséges.
    """

    # Ha az előző pipeline-lépés nem futott le,
    # nincs mit szenzor-metaadattal kiegészíteni.
    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            "Nem található a MeteoTrentino "
            "állomásjelölt-fájl: "
            f"{INPUT_FILE}"
        )


    stations = pd.read_csv(
        INPUT_FILE
    )


    # Ezeket az oszlopokat mindenképpen várjuk
    # a korábbi állomás-metaadat scriptből.
    required_columns = {
        "station_id",
        "station_name",
        "latitude",
        "longitude",
        "elevation_m",
        "elevation_band",
        "operation_start_raw",
        "operation_end_raw",
        "nearest_era5_grid_id",
        "nearest_era5_distance_km",
    }


    missing_columns = (
        required_columns
        -
        set(
            stations.columns
        )
    )


    # Ha egy szükséges mező hiányzik,
    # inkább leállunk, mint hogy hibás join készüljön.
    if missing_columns:

        raise ValueError(
            "Hiányzó oszlopok az állomásjelölt-fájlból: "
            f"{sorted(missing_columns)}"
        )


    # Az állomáskódot egységes string formátumra hozzuk.
    #
    # Példa:
    # T0010
    # T0103
    stations[
        "station_id"
    ] = (
        stations[
            "station_id"
        ]
        .astype(str)
        .str.strip()
        .str.upper()
    )


    print(
        f"Beolvasott MeteoTrentino állomásjelöltek: "
        f"{len(stations)}"
    )


    return stations


# ------------------------------------------------------------
# 4. SENSOR METAADAT LETÖLTÉSE
# ------------------------------------------------------------

def download_sensor_metadata() -> bytes:
    """
    Letölti a MeteoTrentino hivatalos sensor inventory
    teljes szerverválaszát.

    Az eredeti választ változtatás nélkül elmentjük
    a data/raw könyvtárba.
    """

    RAW_OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    print(
        "MeteoTrentino szenzor-metaadatok letöltése..."
    )


    # User-Agent fejlécet használunk,
    # hogy a szerver normál böngésző jellegű
    # kérésként kezelje a kapcsolatot.
    request = urllib.request.Request(
        SENSOR_URL,
        headers={
            "User-Agent": (
                "Mozilla/5.0 "
                "dolomites-cds-thesis"
            ),
        },
    )


    # Legfeljebb 60 másodpercet várunk a válaszra.
    with urllib.request.urlopen(
        request,
        timeout=60,
    ) as response:

        content = response.read()


    # A raw választ változtatás nélkül mentjük el.
    with open(
        RAW_SENSOR_FILE,
        "wb",
    ) as output_file:

        output_file.write(
            content
        )


    print(
        f"  Raw válasz mentve: "
        f"{RAW_SENSOR_FILE}"
    )


    return content


# ------------------------------------------------------------
# 5. ASMX VÁLASZ FELDOLGOZÁSA
# ------------------------------------------------------------

def parse_service_response(
    content: bytes,
):
    """
    JSON objektummá alakítja a MeteoTrentino
    webservice válaszát.

    Az ASP.NET ASMX szolgáltatás többféle
    válaszformátumot használhat:

    - közvetlen JSON,
    - JSON-string,
    - XML-be csomagolt JSON.

    Emiatt a függvény mindhárom formát kezeli.
    """

    # utf-8-sig használatával az esetleges
    # UTF-8 BOM sem okoz problémát.
    text = (
        content
        .decode(
            "utf-8-sig",
            errors="replace",
        )
        .strip()
    )


    # --------------------------------------------------------
    # 5.1. KÖZVETLEN JSON
    # --------------------------------------------------------

    try:

        payload = json.loads(
            text
        )


        # Ritkán maga a JSON egy újabb
        # JSON-stringet tartalmazhat.
        if isinstance(
            payload,
            str,
        ):

            nested_text = (
                html.unescape(
                    payload
                )
                .strip()
            )


            try:

                return json.loads(
                    nested_text
                )

            except json.JSONDecodeError:

                return payload


        return payload


    except json.JSONDecodeError:

        pass


    # --------------------------------------------------------
    # 5.2. XML-BE CSOMAGOLT JSON
    # --------------------------------------------------------

    try:

        root = ET.fromstring(
            text
        )

    except ET.ParseError as error:

        raise ValueError(
            "A MeteoTrentino sensor API válasza "
            "sem JSON-ként, sem XML-ként nem "
            "értelmezhető."
        ) from error


    json_candidates = []


    # Megkeressük az XML-ben a JSON-nak
    # látszó szöveges blokkokat.
    for element in root.iter():

        if element.text is None:

            continue


        candidate = (
            html.unescape(
                element.text
            )
            .strip()
        )


        if (
            candidate.startswith("{")
            or
            candidate.startswith("[")
        ):

            json_candidates.append(
                candidate
            )


    if not json_candidates:

        raise ValueError(
            "Az XML válaszban nem található "
            "feldolgozható JSON-tartalom."
        )


    # A leghosszabb JSON-blokk várhatóan
    # maga a teljes válasz.
    json_text = max(
        json_candidates,
        key=len,
    )


    try:

        return json.loads(
            json_text
        )

    except json.JSONDecodeError as error:

        raise ValueError(
            "Az XML-ből kinyert sensor adat "
            "nem értelmezhető JSON-ként."
        ) from error


# ------------------------------------------------------------
# 6. TRUE / FALSE ÉRTÉKEK BIZTONSÁGOS FELDOLGOZÁSA
# ------------------------------------------------------------

def parse_boolean(
    value,
) -> bool:
    """
    A MeteoTrentino sensor mezőit Python bool értékké alakítja.

    A szolgáltatás jelenleg stringként adja vissza:

        "true"
        "false"

    A függvény azonban néhány más általános formát
    is biztonságosan kezel.
    """

    # Ha már valódi Python boolean,
    # egyszerűen visszaadjuk.
    if isinstance(
        value,
        bool,
    ):

        return value


    # Hiányzó értéket False-ként kezelünk.
    if value is None:

        return False


    normalized = (
        str(
            value
        )
        .strip()
        .lower()
    )


    # Elfogadott igaz értékek.
    if normalized in {
        "true",
        "1",
        "yes",
        "si",
        "sì",
    }:

        return True


    # Minden más érték False.
    return False


# ------------------------------------------------------------
# 7. SENSOR INVENTORY FELDOLGOZÁSA
# ------------------------------------------------------------

def create_sensor_inventory(
    payload,
) -> pd.DataFrame:
    """
    A MeteoTrentino JSON válaszából állomásonként
    egy sort tartalmazó sensor inventory-t készít.

    A diagnosztikai futás alapján a struktúra:

        payload["dotazioneSensori"]

    ahol minden listaelem egy meteorológiai állomás.
    """

    # Ellenőrizzük, hogy valóban dictionary-t kaptunk.
    if not isinstance(
        payload,
        dict,
    ):

        raise ValueError(
            "A MeteoTrentino sensor válasz "
            "legfelső szintje nem dictionary."
        )


    # Ellenőrizzük a dokumentált / ténylegesen
    # megfigyelt fő kulcsot.
    if "dotazioneSensori" not in payload:

        raise ValueError(
            "A MeteoTrentino válaszban nem található "
            "a 'dotazioneSensori' mező."
        )


    sensor_records = (
        payload[
            "dotazioneSensori"
        ]
    )


    # A dotazioneSensori értékének listának kell lennie.
    if not isinstance(
        sensor_records,
        list,
    ):

        raise ValueError(
            "'dotazioneSensori' nem lista."
        )


    print(
        f"Sensor API állomásrekordok száma: "
        f"{len(sensor_records)}"
    )


    rows = []


    # --------------------------------------------------------
    # MINDEN SENSOR-REKORD FELDOLGOZÁSA
    # --------------------------------------------------------

    for record in sensor_records:

        if not isinstance(
            record,
            dict,
        ):

            continue


        # A MeteoTrentino állomáskód.
        station_id = (
            str(
                record.get(
                    "staz",
                    "",
                )
            )
            .strip()
            .upper()
        )


        # Üres állomáskódú rekordot nem használunk.
        if not station_id:

            continue


        # A MeteoTrentino explicit true / false
        # mezőiből valódi Python boolean értékeket készítünk.
        has_temperature = (
            parse_boolean(
                record.get(
                    "temperatura"
                )
            )
        )


        has_precipitation = (
            parse_boolean(
                record.get(
                    "precipitazione"
                )
            )
        )


        has_wind = (
            parse_boolean(
                record.get(
                    "vento"
                )
            )
        )


        has_humidity = (
            parse_boolean(
                record.get(
                    "umidita"
                )
            )
        )


        has_pressure = (
            parse_boolean(
                record.get(
                    "pressione"
                )
            )
        )


        has_radiation = (
            parse_boolean(
                record.get(
                    "radiazione"
                )
            )
        )


        has_snow = (
            parse_boolean(
                record.get(
                    "neve"
                )
            )
        )


        # A projekt elsődleges minimumkövetelménye:
        #
        # ugyanazon állomáson legyen
        # hőmérséklet ÉS csapadék.
        has_core_variables = (
            has_temperature
            and
            has_precipitation
        )


        # Megszámoljuk, összesen hány különböző
        # meteorológiai sensor-típus érhető el.
        available_sensor_count = sum(
            [
                has_temperature,
                has_precipitation,
                has_wind,
                has_humidity,
                has_pressure,
                has_radiation,
                has_snow,
            ]
        )


        rows.append(
            {
                "station_id": station_id,

                "has_temperature_sensor": (
                    has_temperature
                ),

                "has_precipitation_sensor": (
                    has_precipitation
                ),

                "has_core_variables": (
                    has_core_variables
                ),

                "has_wind_sensor": (
                    has_wind
                ),

                "has_humidity_sensor": (
                    has_humidity
                ),

                "has_pressure_sensor": (
                    has_pressure
                ),

                "has_radiation_sensor": (
                    has_radiation
                ),

                "has_snow_sensor": (
                    has_snow
                ),

                "available_sensor_count": (
                    available_sensor_count
                ),
            }
        )


    inventory = pd.DataFrame(
        rows
    )


    if inventory.empty:

        raise ValueError(
            "A MeteoTrentino sensor inventory üres."
        )


    # --------------------------------------------------------
    # DUPLIKÁLT ÁLLOMÁSKÓD ELLENŐRZÉSE
    # --------------------------------------------------------

    duplicated_station_ids = (
        inventory[
            inventory[
                "station_id"
            ]
            .duplicated(
                keep=False
            )
        ]
    )


    if not duplicated_station_ids.empty:

        duplicate_ids = sorted(
            duplicated_station_ids[
                "station_id"
            ]
            .unique()
            .tolist()
        )


        raise ValueError(
            "Duplikált állomáskód található "
            "a sensor API válaszban: "
            f"{duplicate_ids}"
        )


    return inventory


# ------------------------------------------------------------
# 8. MŰKÖDÉSI DÁTUMOK FELDOLGOZÁSA
# ------------------------------------------------------------

def parse_operation_dates(
    dataframe: pd.DataFrame,
) -> pd.DataFrame:
    """
    Feldolgozza a korábbi MeteoTrentino állomáslistából
    származó működési kezdő- és végdátumokat.

    Fontos:
    ezek állomás-metaadatok.

    Nem garantálják, hogy minden napon és minden
    meteorológiai változóból létezik mérés.

    A valódi időbeli lefedettséget a következő
    pipeline-lépésben külön ellenőrizzük.
    """

    result = dataframe.copy()


    # A diagnosztikai futás alapján a dátumok
    # ISO formátumúak:
    #
    # YYYY-MM-DD
    #
    # Ezért explicit format paramétert használunk.
    #
    # Ezzel megszüntetjük a korábbi
    # dayfirst=True figyelmeztetést is.
    result[
        "operation_start"
    ] = pd.to_datetime(
        result[
            "operation_start_raw"
        ],
        format="%Y-%m-%d",
        errors="coerce",
    )


    result[
        "operation_end"
    ] = pd.to_datetime(
        result[
            "operation_end_raw"
        ],
        format="%Y-%m-%d",
        errors="coerce",
    )


    # Külön év oszlopokat készítünk,
    # mert a shortlistnél könnyebb ezeket használni.
    result[
        "operation_start_year"
    ] = (
        result[
            "operation_start"
        ]
        .dt
        .year
    )


    result[
        "operation_end_year"
    ] = (
        result[
            "operation_end"
        ]
        .dt
        .year
    )


    # Ha nincs záródátum,
    # metaadat-szinten aktívnak tekintjük az állomást.
    #
    # Ezt később a tényleges historikus adatokkal
    # is ellenőrizni fogjuk.
    result[
        "metadata_active"
    ] = (
        result[
            "operation_end"
        ]
        .isna()
    )


    return result


# ------------------------------------------------------------
# 9. ÁLLOMÁSJELÖLTEK KIEGÉSZÍTÉSE
# ------------------------------------------------------------

def enrich_candidates(
    stations: pd.DataFrame,
    sensor_inventory: pd.DataFrame,
) -> pd.DataFrame:
    """
    Összekapcsolja a 189 ERA5-domainben található
    MeteoTrentino állomásjelöltet a sensor inventory-val.
    """

    # Megjegyezzük, mely állomáskódok szerepelnek
    # ténylegesen a sensor API-ban.
    sensor_station_ids = set(
        sensor_inventory[
            "station_id"
        ]
    )


    # Bal oldali join:
    #
    # mind a 189 állomásjelölt megmarad akkor is,
    # ha az adott állomás nem szerepel a sensor API-ban.
    result = (
        stations
        .merge(
            sensor_inventory,
            on="station_id",
            how="left",
        )
    )


    # Ez külön jelzi,
    # hogy az állomáshoz találtunk-e sensor rekordot.
    result[
        "sensor_metadata_found"
    ] = (
        result[
            "station_id"
        ]
        .isin(
            sensor_station_ids
        )
    )


    # --------------------------------------------------------
    # HIÁNYZÓ SENSOR FLAG-EK KITÖLTÉSE
    # --------------------------------------------------------

    sensor_boolean_columns = [
        "has_temperature_sensor",
        "has_precipitation_sensor",
        "has_core_variables",
        "has_wind_sensor",
        "has_humidity_sensor",
        "has_pressure_sensor",
        "has_radiation_sensor",
        "has_snow_sensor",
    ]


    # Ha egy állomás nem szerepel a sensor API-ban,
    # a sensor flag-eket False-ra állítjuk.
    #
    # Ez NEM azt bizonyítja, hogy történetileg soha nem volt
    # ilyen mérés az állomáson.
    #
    # Csak azt jelenti, hogy a jelenlegi sensor inventory
    # szerint nincs ilyen szenzor-metaadat.
    for column in sensor_boolean_columns:

        result[
            column
        ] = (
            result[
                column
            ]
            .fillna(
                False
            )
            .astype(
                bool
            )
        )


    # Hiányzó sensor-rekord esetén nulla.
    result[
        "available_sensor_count"
    ] = (
        result[
            "available_sensor_count"
        ]
        .fillna(
            0
        )
        .astype(
            int
        )
    )


    # --------------------------------------------------------
    # MŰKÖDÉSI DÁTUMOK
    # --------------------------------------------------------

    result = parse_operation_dates(
        result
    )


    # --------------------------------------------------------
    # ELŐZETES SENSOR-SZŰRÉS
    # --------------------------------------------------------

    # A jelenlegi elsődleges minimumfeltétel:
    #
    # - hőmérséklet
    # - csapadék
    #
    # mindkettő legyen elérhető.
    #
    # Ez még NEM jelenti azt, hogy az állomás
    # bekerül a végleges validációs mintába.
    result[
        "passes_sensor_preselection"
    ] = (
        result[
            "sensor_metadata_found"
        ]
        &
        result[
            "has_core_variables"
        ]
    )


    # --------------------------------------------------------
    # RENDEZÉS
    # --------------------------------------------------------

    # Az előzetesen alkalmas állomások kerülnek előre.
    #
    # Azokon belül:
    #
    # 1. régebbi működési kezdet,
    # 2. több elérhető sensor,
    # 3. kisebb ERA5-távolság
    #
    # szerint rendezzük a listát.
    #
    # Ez még csak praktikus rendezés,
    # nem a végleges tudományos scoring.
    result = (
        result
        .sort_values(
            [
                "passes_sensor_preselection",
                "operation_start_year",
                "available_sensor_count",
                "nearest_era5_distance_km",
            ],
            ascending=[
                False,
                True,
                False,
                True,
            ],
            na_position="last",
        )
        .reset_index(
            drop=True
        )
    )


    return result


# ------------------------------------------------------------
# 10. OUTPUT FÁJLOK MENTÉSE
# ------------------------------------------------------------

def save_outputs(
    sensor_inventory: pd.DataFrame,
    enriched: pd.DataFrame,
) -> None:
    """
    Elmenti a sensor inventory-t és a kiegészített
    állomásjelölt-listát CSV formátumban.
    """

    SENSOR_INVENTORY_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )


    # Közvetlen sensor inventory.
    sensor_inventory.to_csv(
        SENSOR_INVENTORY_FILE,
        index=False,
    )


    # Teljes, metaadatokkal kiegészített jelöltlista.
    enriched.to_csv(
        ENRICHED_OUTPUT_FILE,
        index=False,
    )


# ------------------------------------------------------------
# 11. TERMINÁL ÖSSZEFOGLALÓ
# ------------------------------------------------------------

def print_summary(
    sensor_inventory: pd.DataFrame,
    enriched: pd.DataFrame,
) -> None:
    """
    Kiírja a sensor-feldolgozás legfontosabb eredményeit.
    """

    total_candidates = len(
        enriched
    )


    sensor_api_station_count = len(
        sensor_inventory
    )


    sensor_metadata_count = int(
        enriched[
            "sensor_metadata_found"
        ]
        .sum()
    )


    temperature_count = int(
        enriched[
            "has_temperature_sensor"
        ]
        .sum()
    )


    precipitation_count = int(
        enriched[
            "has_precipitation_sensor"
        ]
        .sum()
    )


    core_count = int(
        enriched[
            "has_core_variables"
        ]
        .sum()
    )


    wind_count = int(
        enriched[
            "has_wind_sensor"
        ]
        .sum()
    )


    humidity_count = int(
        enriched[
            "has_humidity_sensor"
        ]
        .sum()
    )


    pressure_count = int(
        enriched[
            "has_pressure_sensor"
        ]
        .sum()
    )


    radiation_count = int(
        enriched[
            "has_radiation_sensor"
        ]
        .sum()
    )


    snow_count = int(
        enriched[
            "has_snow_sensor"
        ]
        .sum()
    )


    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO SENSOR-ELEMZÉS ELKÉSZÜLT ✅"
    )

    print(
        "============================================"
    )


    print()

    print(
        f"Sensor API állomások összesen: "
        f"{sensor_api_station_count}"
    )


    print(
        f"ERA5-domain állomásjelöltek: "
        f"{total_candidates}"
    )


    print(
        f"Sensor-metaadat megtalálva: "
        f"{sensor_metadata_count}/{total_candidates}"
    )


    print()

    print(
        "FŐ VÁLTOZÓK:"
    )


    print(
        f"  Hőmérséklet: "
        f"{temperature_count} állomás"
    )


    print(
        f"  Csapadék: "
        f"{precipitation_count} állomás"
    )


    print(
        f"  Hőmérséklet + csapadék: "
        f"{core_count} állomás"
    )


    print()

    print(
        "TOVÁBBI VÁLTOZÓK:"
    )


    print(
        f"  Szél: "
        f"{wind_count} állomás"
    )


    print(
        f"  Páratartalom: "
        f"{humidity_count} állomás"
    )


    print(
        f"  Légnyomás: "
        f"{pressure_count} állomás"
    )


    print(
        f"  Sugárzás: "
        f"{radiation_count} állomás"
    )


    print(
        f"  Hó: "
        f"{snow_count} állomás"
    )


    # --------------------------------------------------------
    # CORE JELÖLTEK
    # --------------------------------------------------------

    core_candidates = (
        enriched[
            enriched[
                "passes_sensor_preselection"
            ]
        ]
        .copy()
    )


    print()

    print(
        "HŐMÉRSÉKLET + CSAPADÉK JELÖLTEK "
        "MAGASSÁGI KATEGÓRIÁNKÉNT:"
    )


    if core_candidates.empty:

        print(
            "  Nincs megfelelő jelölt."
        )

    else:

        elevation_counts = (
            core_candidates[
                "elevation_band"
            ]
            .value_counts()
        )


        for category, count in elevation_counts.items():

            print(
                f"  - {category}: "
                f"{count} állomás"
            )


    # --------------------------------------------------------
    # ELSŐ 20 JELÖLT
    # --------------------------------------------------------

    print()

    print(
        "ELSŐ 20 SENSOR-SZEMPONTBÓL "
        "ALKALMAS JELÖLT:"
    )


    display_candidates = (
        core_candidates
        .head(
            20
        )
    )


    if display_candidates.empty:

        print(
            "  Nincs megjeleníthető jelölt."
        )

    else:

        for row in display_candidates.itertuples():

            start_year = (
                int(
                    row.operation_start_year
                )
                if pd.notna(
                    row.operation_start_year
                )
                else
                "?"
            )


            elevation = (
                int(
                    row.elevation_m
                )
                if pd.notna(
                    row.elevation_m
                )
                else
                "?"
            )


            print(
                f"  - {row.station_name} "
                f"[{row.station_id}] | "
                f"{elevation} m | "
                f"{row.elevation_band} | "
                f"kezdés: {start_year} | "
                f"szenzorok: {row.available_sensor_count} | "
                f"ERA5 #{row.nearest_era5_grid_id} | "
                f"{row.nearest_era5_distance_km:.2f} km"
            )


    print()

    print(
        "Kimenetek:"
    )


    print(
        f"  {SENSOR_INVENTORY_FILE}"
    )


    print(
        f"  {ENRICHED_OUTPUT_FILE}"
    )


    print(
        "============================================"
    )


# ------------------------------------------------------------
# 12. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Lefuttatja a teljes MeteoTrentino
    sensor-metaadat feldolgozási folyamatot.
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOTRENTINO SENSOR-METAADAT ELEMZÉS"
    )

    print(
        "============================================"
    )


    # --------------------------------------------------------
    # 12.1. ÁLLOMÁSJELÖLTEK BETÖLTÉSE
    # --------------------------------------------------------

    stations = (
        load_station_candidates()
    )


    # --------------------------------------------------------
    # 12.2. SENSOR API LETÖLTÉSE
    # --------------------------------------------------------

    raw_content = (
        download_sensor_metadata()
    )


    # --------------------------------------------------------
    # 12.3. API-VÁLASZ PARSOLÁSA
    # --------------------------------------------------------

    payload = (
        parse_service_response(
            raw_content
        )
    )


    print(
        "Sensor API válasz sikeresen feldolgozva."
    )


    # --------------------------------------------------------
    # 12.4. SENSOR INVENTORY ELŐÁLLÍTÁSA
    # --------------------------------------------------------

    sensor_inventory = (
        create_sensor_inventory(
            payload
        )
    )


    # --------------------------------------------------------
    # 12.5. ÁLLOMÁSJELÖLTEK KIEGÉSZÍTÉSE
    # --------------------------------------------------------

    enriched = (
        enrich_candidates(
            stations,
            sensor_inventory,
        )
    )


    # --------------------------------------------------------
    # 12.6. EREDMÉNYEK MENTÉSE
    # --------------------------------------------------------

    save_outputs(
        sensor_inventory,
        enriched,
    )


    # --------------------------------------------------------
    # 12.7. TERMINÁL ÖSSZEFOGLALÓ
    # --------------------------------------------------------

    print_summary(
        sensor_inventory,
        enriched,
    )


# ------------------------------------------------------------
# 13. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

# A main() csak közvetlen scriptfuttatáskor indul el.
#
# Ha ezt a fájlt később modulból importálnánk,
# a teljes pipeline nem futna le automatikusan.
if __name__ == "__main__":
    main()