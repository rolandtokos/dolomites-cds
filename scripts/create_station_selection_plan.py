"""
Meteorológiai állomás-kiválasztási terv készítése
=================================================

Mit csinál ez a script?
-----------------------
A korábban elkészített GIS / NUTS 3 lefedettségi elemzés eredményéből
automatikusan létrehoz egy meteorológiai állomás-kiválasztási tervet.

A script:

1. Beolvassa az ERA5 vizsgálati terület NUTS 3 lefedettségét.
2. Csak azokat a NUTS 3 térségeket tartja meg,
   amelyekben tényleges ERA5-rácspontközéppont található.
3. Minden térséghez hozzárendeli:
   - az országot,
   - a hivatalos meteorológiai adatforrást,
   - a tervezett állomások számát,
   - az állomásválasztási stratégiát,
   - a prioritást.
4. Ellenőrzi, hogy:
   - mind az 50 ERA5-rácspont lefedett-e,
   - pontosan 11 releváns NUTS 3 térség van-e,
   - a tervezett állomások száma 18-e.
5. CSV fájlba menti az állomás-kiválasztási tervet.

Miért van erre szükség?
-----------------------
Az ERA5 validációhoz valódi meteorológiai állomásadatokat fogunk használni.

Nem szeretnénk kézzel vagy véletlenszerűen állomásokat választani.
A cél az, hogy a kiválasztás reprodukálható és szakmailag indokolható legyen.

A meteorológiai állomások kiválasztása ezért közvetlenül az ERA5
térbeli lefedettségéből indul ki.

A nagyobb és hegyvidéki térségekben több, eltérő magasságban fekvő
állomást választunk, míg a kisebb vagy kevés ERA5-rácsponttal
reprezentált területeken egy megfelelő állomás is elegendő lehet.

A létrejövő CSV lesz a következő lépések egyik bemenete:
a tényleges meteorológiai állomások metaadatainak összegyűjtéséhez,
majd az ERA5 ↔ állomás validációhoz.
"""

from pathlib import Path

import pandas as pd


# ------------------------------------------------------------
# 1. INPUT ÉS OUTPUT FÁJLOK
# ------------------------------------------------------------

# A korábbi nemzetközi GIS-elemzés által létrehozott NUTS 3
# lefedettségi táblázat.
#
# Ebben megtalálható többek között:
# - a NUTS 3 térség neve és kódja,
# - a lefedett terület,
# - a térségben található ERA5-rácspontközéppontok száma,
# - a térséget metsző ERA5-cellák száma.
INPUT_FILE = Path(
    "data/processed/analytics/gis/"
    "era5_nuts3_coverage.csv"
)


# A meteorológiai állomásokkal kapcsolatos feldolgozott
# fájlokat külön könyvtárban tároljuk.
OUTPUT_DIR = Path(
    "data/processed/analytics/stations"
)


# A script fő kimenete.
#
# Ez még nem a tényleges állomáslista,
# hanem a kiválasztási terv:
# mely térségből hány állomást szeretnénk,
# és mely hivatalos adatforrásból.
OUTPUT_FILE = (
    OUTPUT_DIR
    /
    "station_selection_plan.csv"
)


# ------------------------------------------------------------
# 2. PROJEKTVALIDÁCIÓS KONSTANSOK
# ------------------------------------------------------------

# A teljes ERA5 vizsgálati területünk 50 rácspontból áll.
#
# Ezzel ellenőrizzük, hogy az állomásválasztási terv
# valóban a teljes vizsgálati területet lefedi.
EXPECTED_GRID_POINTS = 50


# A jelenlegi mintavételi terv szerint összesen
# 18 meteorológiai állomást szeretnénk kiválasztani.
#
# Ez még később módosítható, ha a tényleges állomáshálózat
# vagy az adatok elérhetősége ezt indokolja.
EXPECTED_TARGET_STATIONS = 18


# ------------------------------------------------------------
# 3. HIVATALOS METEOROLÓGIAI ADATFORRÁSOK
# ------------------------------------------------------------

# Minden releváns NUTS 3 térséghez hozzárendeljük azt
# a hivatalos meteorológiai szolgáltatót, amelytől
# a későbbi állomásadatokat beszerezzük.
#
# Fontos, hogy minden esetben hivatalos intézményi
# adatforrásból dolgozzunk, mert ezek kerülnek be
# a szakdolgozat validációs részébe.
SOURCE_CONFIG = {

    # --------------------------------------------------------
    # TRENTINO
    # --------------------------------------------------------

    "Trento": {
        "country": "Italy",
        "provider": "MeteoTrentino",
        "source_group": "Trentino",
        "source_url": (
            "https://www.meteotrentino.it/dati/"
        ),
    },

    # --------------------------------------------------------
    # SÜDTIROL / ALTO ADIGE
    # --------------------------------------------------------

    "Bolzano-Bozen": {
        "country": "Italy",
        "provider": (
            "Provincia Autonoma di Bolzano / "
            "Wetter Südtirol"
        ),
        "source_group": "South Tyrol",
        "source_url": (
            "https://wetter.provinz.bz.it/"
            "de/download-messdaten"
        ),
    },

    # --------------------------------------------------------
    # VENETO
    # --------------------------------------------------------

    # Belluno a projekt egyik legfontosabb hegyvidéki térsége.
    "Belluno": {
        "country": "Italy",
        "provider": "ARPAV",
        "source_group": "Veneto",
        "source_url": (
            "https://www.arpa.veneto.it/"
            "dati-ambientali/dati-storici/"
            "meteo-idro-nivo"
        ),
    },

    "Treviso": {
        "country": "Italy",
        "provider": "ARPAV",
        "source_group": "Veneto",
        "source_url": (
            "https://www.arpa.veneto.it/"
            "dati-ambientali/dati-storici/"
            "meteo-idro-nivo"
        ),
    },

    "Vicenza": {
        "country": "Italy",
        "provider": "ARPAV",
        "source_group": "Veneto",
        "source_url": (
            "https://www.arpa.veneto.it/"
            "dati-ambientali/dati-storici/"
            "meteo-idro-nivo"
        ),
    },

    "Venezia": {
        "country": "Italy",
        "provider": "ARPAV",
        "source_group": "Veneto",
        "source_url": (
            "https://www.arpa.veneto.it/"
            "dati-ambientali/dati-storici/"
            "meteo-idro-nivo"
        ),
    },

    # --------------------------------------------------------
    # FRIULI-VENEZIA GIULIA
    # --------------------------------------------------------

    "Pordenone": {
        "country": "Italy",
        "provider": "ARPA FVG / OSMER",
        "source_group": "Friuli-Venezia Giulia",
        "source_url": (
            "https://www.meteo.fvg.it/"
            "archivio.php?p=dati"
        ),
    },

    "Udine": {
        "country": "Italy",
        "provider": "ARPA FVG / OSMER",
        "source_group": "Friuli-Venezia Giulia",
        "source_url": (
            "https://www.meteo.fvg.it/"
            "archivio.php?p=dati"
        ),
    },

    # --------------------------------------------------------
    # AUSZTRIA
    # --------------------------------------------------------

    "Osttirol": {
        "country": "Austria",
        "provider": "GeoSphere Austria",
        "source_group": "Tirol",
        "source_url": (
            "https://data.hub.geosphere.at/"
        ),
    },

    "Oberkärnten": {
        "country": "Austria",
        "provider": "GeoSphere Austria",
        "source_group": "Kärnten",
        "source_url": (
            "https://data.hub.geosphere.at/"
        ),
    },

    # --------------------------------------------------------
    # LOMBARDIA
    # --------------------------------------------------------

    "Brescia": {
        "country": "Italy",
        "provider": "ARPA Lombardia",
        "source_group": "Lombardia",
        "source_url": (
            "https://www.arpalombardia.it/"
            "temi-ambientali/meteo-e-clima/"
        ),
    },
}


# ------------------------------------------------------------
# 4. TERVEZETT ÁLLOMÁSSZÁM TÉRSÉGENKÉNT
# ------------------------------------------------------------

# Nem minden térséghez választunk ugyanannyi állomást.
#
# A három legfontosabb alpesi területen:
# - Bolzano-Bozen
# - Trento
# - Belluno
#
# három állomást szeretnénk.
#
# Ezeknél fontos a különböző tengerszint feletti
# magasságok reprezentálása.
#
# Osttirolból két állomást tervezünk.
#
# A kisebb vagy kevés ERA5-rácsponttal rendelkező
# területekhez egy-egy reprezentatív állomást választunk.
TARGET_STATIONS = {

    "Bolzano-Bozen": 3,

    "Trento": 3,

    "Belluno": 3,

    "Osttirol": 2,

    "Treviso": 1,

    "Pordenone": 1,

    "Udine": 1,

    "Vicenza": 1,

    "Venezia": 1,

    "Oberkärnten": 1,

    "Brescia": 1,
}


# ------------------------------------------------------------
# 5. ÁLLOMÁSVÁLASZTÁSI STRATÉGIA
# ------------------------------------------------------------

# A célállomások száma önmagában nem elég.
#
# A későbbi automatikus és kézi állomásválasztásnál azt is
# dokumentáljuk, hogy milyen típusú állomásokat szeretnénk.
#
# A hegyvidéki régióknál különösen fontos a magassági
# változatosság, mert az ERA5 viszonylag durva térbeli
# felbontása miatt a valós topográfia jelentősen eltérhet
# a modellrács reprezentatív magasságától.
SELECTION_STRATEGY = {

    "Bolzano-Bozen": (
        "3 állomás: "
        "völgyi + középmagas + magashegyi"
    ),

    "Trento": (
        "3 állomás: "
        "völgyi + középmagas + magashegyi"
    ),

    "Belluno": (
        "3 állomás: "
        "völgyi + középmagas + magashegyi"
    ),

    "Osttirol": (
        "2 állomás: "
        "völgyi + magasabb hegyvidéki"
    ),

    "Treviso": (
        "1 reprezentatív állomás, "
        "ERA5-rácspontokhoz közel"
    ),

    "Pordenone": (
        "1 reprezentatív állomás, "
        "lehetőleg hegyvidéki/peremhegységi"
    ),

    "Udine": (
        "1 reprezentatív állomás, "
        "lehetőleg északi/hegyvidéki térségből"
    ),

    "Vicenza": (
        "1 reprezentatív állomás, "
        "lehetőleg prealpi térségből"
    ),

    "Venezia": (
        "1 reprezentatív síkvidéki/tengerparti állomás"
    ),

    "Oberkärnten": (
        "1 reprezentatív hegyvidéki állomás"
    ),

    "Brescia": (
        "1 reprezentatív állomás "
        "a vizsgálati terület keleti részéről"
    ),
}


# ------------------------------------------------------------
# 6. PRIORITÁS MEGHATÁROZÁSA
# ------------------------------------------------------------

def calculate_priority(
    grid_points: int,
    target_stations: int,
) -> str:
    """
    Meghatározza egy NUTS 3 térség állomáskeresési prioritását.

    A prioritás azt jelzi, hogy a következő lépésben
    mely térségek állomáshálózatát kell alaposabban átnézni.

    Magas prioritás:
        legalább 3 állomást szeretnénk.

    Közepes prioritás:
        2 állomást szeretnénk, vagy legalább
        4 ERA5-rácspont található a térségben.

    Normál prioritás:
        minden más eset.
    """

    # A háromállomásos térségek jelentik a validáció
    # legfontosabb hegyvidéki területeit.
    if target_stations >= 3:
        return "magas"

    # Ha két állomást szeretnénk, vagy sok ERA5-pont
    # található a térségben, közepes prioritást kap.
    if target_stations == 2:
        return "közepes"

    if grid_points >= 4:
        return "közepes"

    # A kisebb lefedettségű területeken egy jól megválasztott
    # reprezentatív állomás elegendő lehet.
    return "normál"


# ------------------------------------------------------------
# 7. FŐPROGRAM
# ------------------------------------------------------------

def main() -> None:
    """
    Elkészíti a meteorológiai állomás-kiválasztási tervet.

    A folyamat:
    - NUTS 3 lefedettség beolvasása
    - releváns térségek szűrése
    - meteorológiai szolgáltatók hozzárendelése
    - állomásszám és stratégia meghatározása
    - validáció
    - CSV export
    """

    print()

    print(
        "============================================"
    )

    print(
        "METEOROLÓGIAI ÁLLOMÁSVÁLASZTÁSI TERV"
    )

    print(
        "============================================"
    )


    # --------------------------------------------------------
    # 7.1. INPUT FÁJL ELLENŐRZÉSE
    # --------------------------------------------------------

    # Ha a korábbi GIS-elemzés nem készült el,
    # akkor nincs miből meghatározni az állomásválasztást.
    if not INPUT_FILE.exists():

        raise FileNotFoundError(
            f"Nem található input fájl: "
            f"{INPUT_FILE}"
        )


    # A NUTS 3 lefedettségi eredmények beolvasása.
    coverage = pd.read_csv(
        INPUT_FILE
    )


    # --------------------------------------------------------
    # 7.2. ELVÁRT OSZLOPOK ELLENŐRZÉSE
    # --------------------------------------------------------

    # Ezek az oszlopok szükségesek ahhoz,
    # hogy a térségek lefedettségét és súlyát értékelni tudjuk.
    required_columns = {
        "nuts_code",
        "nuts_name",
        "coverage_area_km2",
        "coverage_share_percent",
        "grid_point_centers",
        "grid_cells_intersecting",
    }


    # Megnézzük, hiányzik-e bármely szükséges oszlop.
    missing_columns = (
        required_columns
        -
        set(
            coverage.columns
        )
    )


    # Ha igen, inkább azonnal hibával leállunk.
    # Így nem készülhet csendben hibás állomásválasztási terv.
    if missing_columns:

        raise ValueError(
            "Hiányzó oszlopok az input fájlból: "
            f"{sorted(missing_columns)}"
        )


    # --------------------------------------------------------
    # 7.3. RELEVÁNS NUTS 3 TÉRSÉGEK KIVÁLASZTÁSA
    # --------------------------------------------------------

    # Csak azokat a NUTS 3 területeket tartjuk meg,
    # amelyekben legalább egy tényleges ERA5-rácspontközéppont van.
    #
    # Ez fontos különbség:
    #
    # egy ERA5-cella széle átlóghat például Verona vagy Padova
    # területére, miközben ott nincs tényleges mintavételi
    # rácspontunk.
    #
    # Ezekhez ezért nem választunk külön meteorológiai állomást.
    coverage = (
        coverage[
            coverage[
                "grid_point_centers"
            ]
            >
            0
        ]
        .copy()
    )


    # Összeszámoljuk, hogy a megmaradt térségek
    # együtt hány ERA5-rácspontot tartalmaznak.
    total_grid_points = int(
        coverage[
            "grid_point_centers"
        ]
        .sum()
    )


    # A teljes 50 pontos ERA5-rácsnak szerepelnie kell.
    #
    # Ha nem 50-et kapunk, akkor valamely vizsgálati terület
    # kimaradt, ami torzítaná a későbbi validációt.
    if total_grid_points != EXPECTED_GRID_POINTS:

        raise ValueError(
            "A kiválasztott NUTS 3 térségek "
            "nem fedik le mind az 50 ERA5-rácspontot. "
            f"Kapott összeg: {total_grid_points}"
        )


    # --------------------------------------------------------
    # 7.4. ÁLLOMÁSVÁLASZTÁSI TERV FELÉPÍTÉSE
    # --------------------------------------------------------

    rows = []


    # Minden releváns NUTS 3 térséghez hozzárendeljük
    # a meteorológiai adatforrást és a mintavételi stratégiát.
    for row in coverage.itertuples():

        nuts_name = row.nuts_name


        # Ellenőrizzük, hogy minden térséghez megadtuk-e
        # a hivatalos meteorológiai adatforrást.
        if nuts_name not in SOURCE_CONFIG:

            raise ValueError(
                "Nincs adatforrás-konfiguráció "
                f"ehhez a térséghez: {nuts_name}"
            )


        # Ellenőrizzük, hogy minden térséghez meghatároztuk-e,
        # hány meteorológiai állomást szeretnénk használni.
        if nuts_name not in TARGET_STATIONS:

            raise ValueError(
                "Nincs célállomásszám "
                f"ehhez a térséghez: {nuts_name}"
            )


        # Az adott térség adatforrás-konfigurációja.
        source = (
            SOURCE_CONFIG[
                nuts_name
            ]
        )


        # Az adott térséghez tervezett állomásszám.
        target_station_count = (
            TARGET_STATIONS[
                nuts_name
            ]
        )


        # ----------------------------------------------------
        # EGY SOR FELÉPÍTÉSE
        # ----------------------------------------------------

        rows.append(
            {
                # Ország.
                "country": (
                    source[
                        "country"
                    ]
                ),

                # Eurostat NUTS 3 azonosító.
                "nuts3_code": (
                    row.nuts_code
                ),

                # NUTS 3 térség neve.
                "nuts3_name": (
                    nuts_name
                ),

                # Az adott térségbe eső tényleges
                # ERA5-rácspontközéppontok száma.
                "era5_grid_points": int(
                    row.grid_point_centers
                ),

                # Azon ERA5-cellák száma,
                # amelyek legalább részben érintik a térséget.
                "era5_cells_intersecting": int(
                    row.grid_cells_intersecting
                ),

                # Az ERA5-domain és a térség metszetének területe.
                "coverage_area_km2": float(
                    row.coverage_area_km2
                ),

                # A teljes ERA5-domain hány százaléka
                # található ebben a NUTS 3 térségben.
                "coverage_share_percent": float(
                    row.coverage_share_percent
                ),

                # Az 50 ERA5-rácspont hány százaléka
                # található ebben a térségben.
                #
                # Ez egy másik reprezentációs mutató,
                # mint a fizikai terület százalékos aránya.
                "domain_grid_share_percent": round(
                    (
                        int(
                            row.grid_point_centers
                        )
                        /
                        EXPECTED_GRID_POINTS
                    )
                    *
                    100.0,
                    2,
                ),

                # Hány meteorológiai állomást tervezünk
                # kiválasztani ebből a térségből.
                "target_station_count": (
                    target_station_count
                ),

                # Segít meghatározni,
                # mely térségek állomáskeresése a legfontosabb.
                "priority": (
                    calculate_priority(
                        int(
                            row.grid_point_centers
                        ),
                        target_station_count,
                    )
                ),

                # Rövid szakmai indoklás arról,
                # milyen típusú állomásokat keresünk.
                "selection_strategy": (
                    SELECTION_STRATEGY[
                        nuts_name
                    ]
                ),

                # Hivatalos meteorológiai adatgazda.
                "provider": (
                    source[
                        "provider"
                    ]
                ),

                # Nagyobb meteorológiai / közigazgatási
                # adatforrás-csoport.
                "source_group": (
                    source[
                        "source_group"
                    ]
                ),

                # Hivatalos adatforrás weboldala.
                "source_url": (
                    source[
                        "source_url"
                    ]
                ),

                # Ez jelzi, hogy a tényleges állomások
                # kiválasztása még nem történt meg.
                "status": (
                    "állomásjelöltek keresése szükséges"
                ),
            }
        )


    # A listából pandas DataFrame-et készítünk.
    plan = pd.DataFrame(
        rows
    )


    # --------------------------------------------------------
    # 7.5. TÉRSÉGEK RENDEZÉSE
    # --------------------------------------------------------

    # Előre kerülnek azok a térségek:
    #
    # 1. ahonnan több állomást szeretnénk,
    # 2. ahol több ERA5-rácspont található.
    #
    # Így a későbbi állomáskeresésnél először a legfontosabb
    # területekkel tudunk foglalkozni.
    plan = (
        plan
        .sort_values(
            [
                "target_station_count",
                "era5_grid_points",
            ],
            ascending=[
                False,
                False,
            ],
        )
        .reset_index(
            drop=True
        )
    )


    # --------------------------------------------------------
    # 7.6. VALIDÁCIÓ
    # --------------------------------------------------------

    # Összeszámoljuk a tervezett meteorológiai állomásokat.
    total_target_stations = int(
        plan[
            "target_station_count"
        ]
        .sum()
    )


    # Jelenlegi tervünk 18 állomással számol.
    #
    # Ha a konfigurációban valamit később megváltoztatunk,
    # ez az ellenőrzés megakadályozza, hogy észrevétlenül
    # eltérjen a tényleges állomásszám.
    if (
        total_target_stations
        !=
        EXPECTED_TARGET_STATIONS
    ):

        raise ValueError(
            "Hibás célállomásszám. "
            f"Várt: {EXPECTED_TARGET_STATIONS}; "
            f"kapott: {total_target_stations}"
        )


    # A GIS-elemzés alapján pontosan 11 NUTS 3 térségben
    # található legalább egy ERA5-rácspontközéppont.
    if len(plan) != 11:

        raise ValueError(
            "Hibás NUTS 3 térségszám. "
            f"Várt: 11; kapott: {len(plan)}"
        )


    # --------------------------------------------------------
    # 7.7. OUTPUT KÖNYVTÁR LÉTREHOZÁSA
    # --------------------------------------------------------

    # Ha még nem létezik a stations könyvtár,
    # automatikusan létrehozzuk.
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )


    # --------------------------------------------------------
    # 7.8. CSV MENTÉS
    # --------------------------------------------------------

    # A kész állomásválasztási terv CSV-be kerül.
    #
    # A következő állomás-metaadat gyűjtő script
    # ezt a fájlt fogja használni kiindulási alapként.
    plan.to_csv(
        OUTPUT_FILE,
        index=False,
    )


    # --------------------------------------------------------
    # 7.9. TERMINÁL ÖSSZEFOGLALÓ
    # --------------------------------------------------------

    print()

    print(
        f"ERA5-rácspontok lefedve: "
        f"{total_grid_points}/{EXPECTED_GRID_POINTS}"
    )


    print(
        f"Érintett NUTS 3 térségek: "
        f"{len(plan)}"
    )


    print(
        f"Tervezett meteorológiai állomások: "
        f"{total_target_stations}"
    )


    print()

    print(
        "ÁLLOMÁSVÁLASZTÁSI TERV:"
    )


    # Térségenként kiírjuk a legfontosabb információkat,
    # hogy gyorsan ellenőrizhető legyen a terv.
    for row in plan.itertuples():

        print()

        print(
            f"  {row.nuts3_name} "
            f"[{row.nuts3_code}]"
        )

        print(
            f"    ERA5-pontok: "
            f"{row.era5_grid_points}"
        )

        print(
            f"    Célállomások: "
            f"{row.target_station_count}"
        )

        print(
            f"    Forrás: "
            f"{row.provider}"
        )

        print(
            f"    Stratégia: "
            f"{row.selection_strategy}"
        )


    # --------------------------------------------------------
    # 7.10. ADATFORRÁSOK ÖSSZEFOGLALÁSA
    # --------------------------------------------------------

    print()

    print(
        "FORRÁSCSOPORTOK:"
    )


    # Megnézzük, egy meteorológiai szolgáltatóhoz
    # hány NUTS 3 térség és hány tervezett állomás tartozik.
    #
    # Ez később azért is hasznos lesz, mert szolgáltatónként
    # külön letöltő modult fogunk készíteni.
    provider_summary = (
        plan
        .groupby(
            "provider",
            as_index=False,
        )
        .agg(
            nuts3_areas=(
                "nuts3_name",
                "count",
            ),

            target_stations=(
                "target_station_count",
                "sum",
            ),
        )
        .sort_values(
            "target_stations",
            ascending=False,
        )
    )


    # Kiírjuk, mely szolgáltatótól várható
    # hány meteorológiai állomás.
    for row in provider_summary.itertuples():

        print(
            f"  - {row.provider}: "
            f"{row.nuts3_areas} térség, "
            f"{row.target_stations} állomás"
        )


    print()

    print(
        f"Kimenet: {OUTPUT_FILE}"
    )


    print(
        "============================================"
    )


# ------------------------------------------------------------
# 8. SCRIPT INDÍTÁSA
# ------------------------------------------------------------

# Ez biztosítja, hogy a main() csak akkor fusson le,
# ha ezt a fájlt közvetlenül indítjuk el.
#
# Ha később egy másik Python-modul importálná ezt a scriptet,
# akkor a feldolgozás nem indulna el automatikusan.
if __name__ == "__main__":
    main()