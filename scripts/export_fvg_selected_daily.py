"""
A kiválasztott ARPA FVG / OSMER állomások 2010–2025 közötti
napi adatainak egységes exportálása.

A script célja
--------------
A korábban elkészített OSMER lefedettségvizsgálat helyi cache-éből
előállítja a végleges FVG validációhoz szükséges napi állományt.

Kiválasztott állomások
----------------------
Elsődleges validáció:

    ENE - Enemonzo       - 438 m
    PIA - Piancavallo   - 1275 m

Érzékenységi vizsgálat:

    FSP - Forni di Sopra - 922 m

Validációs időszak
------------------
2010-01-01 -> 2025-12-31

A script NEM végez új hálózati letöltést.

A már meglévő cache-fájlokat használja:

    data/raw/stations/fvg/osmer_daily_cache/

Ez azért előnyös, mert:

- reprodukálható az export;
- nem terheljük újra az OSMER szervert;
- pontosan ugyanabból az adatverzióból dolgozunk,
  amelyből a coverage scan készült.

Kimenetek
---------
Egységes napi CSV:

    data/processed/stations/fvg/
        fvg_selected_daily_2010_2025.csv

Egységes napi Parquet:

    data/processed/stations/fvg/
        fvg_selected_daily_2010_2025.parquet

Állomásonkénti összefoglaló:

    data/processed/stations/fvg/
        fvg_selected_daily_summary_2010_2025.csv

Fontos hiányzóérték-kezelés
---------------------------
Az OSMER HTML-tábláiban a "-" karakter hiányzó mérést jelent.

Ez különösen csapadéknál fontos:

    "-" != 0.0 mm

A "-" értéket ezért NaN-ná alakítjuk, míg a valódi 0.0 mm
megmarad nullás csapadékértékként.
"""

from __future__ import annotations


# ============================================================================
# 1. IMPORTOK
# ============================================================================

import json
import re
from io import StringIO
from pathlib import Path

import pandas as pd


# ============================================================================
# 2. PROJEKTÚTVONALAK
# ============================================================================

PROJEKT_GYOKER = Path(__file__).resolve().parents[1]

FVG_NYERS_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "raw"
    / "stations"
    / "fvg"
)

CACHE_KONYVTAR = (
    FVG_NYERS_KONYVTAR
    / "osmer_daily_cache"
)

FVG_FELDOLGOZOTT_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "stations"
    / "fvg"
)

JELOLT_KATALOGUS = (
    FVG_FELDOLGOZOTT_KONYVTAR
    / "fvg_osmer_coverage_candidates.csv"
)

KIMENET_CSV = (
    FVG_FELDOLGOZOTT_KONYVTAR
    / "fvg_selected_daily_2010_2025.csv"
)

KIMENET_PARQUET = (
    FVG_FELDOLGOZOTT_KONYVTAR
    / "fvg_selected_daily_2010_2025.parquet"
)

OSSZEFOGLALO_CSV = (
    FVG_FELDOLGOZOTT_KONYVTAR
    / "fvg_selected_daily_summary_2010_2025.csv"
)


# ============================================================================
# 3. VALIDÁCIÓS IDŐSZAK
# ============================================================================

KEZDO_EV = 2010
ZARO_EV = 2025

KEZDO_DATUM = f"{KEZDO_EV}-01-01"
ZARO_DATUM = f"{ZARO_EV}-12-31"


# ============================================================================
# 4. KIVÁLASZTOTT FVG ÁLLOMÁSOK
# ============================================================================
#
# ENE és PIA a két elsődleges validációs állomás.
#
# FSP érzékenységi állomásként kerül az exportba, így később ugyanazzal
# a validációs pipeline-nal össze tudjuk hasonlítani a fő állomásokkal.

KIVALASZTOTT_ALLOMASOK = {
    "ENE": "primary",
    "PIA": "primary",
    "FSP": "sensitivity",
}


# ============================================================================
# 5. ÁLTALÁNOS SEGÉDFÜGGVÉNYEK
# ============================================================================


def biztonsagos_fajlnev(ertek: str) -> str:
    """
    Fájlrendszerben biztonságosan használható állomáskódot készít.
    """

    tisztitott = re.sub(
        r"[^A-Za-z0-9_.-]+",
        "_",
        ertek,
    )

    return tisztitott.strip("_") or "allomas"


def cache_fajl_utvonala(
    allomas_kod: str,
    ev: int,
) -> Path:
    """
    Visszaadja az adott állomás adott évéhez tartozó cache-fájl útvonalát.

    Az útvonalnak pontosan meg kell egyeznie a korábbi
    scan_fvg_candidate_coverage.py által használt struktúrával.
    """

    biztonsagos_kod = biztonsagos_fajlnev(
        allomas_kod
    )

    return (
        CACHE_KONYVTAR
        / biztonsagos_kod
        / f"{biztonsagos_kod}_{ev}.json"
    )


def oszlop_keresese(
    oszlopok,
    prefix: str,
) -> str:
    """
    Megkeres egy HTML-táblaoszlopot a név eleje alapján.

    Az OSMER megjelenített oszlopnevei például:

        Pioggia mm
        Temp. min °C
        Temp. med °C
        Temp. max °C

    A prefix-alapú keresés kevésbé érzékeny az egységek
    vagy HTML-megjelenítés kisebb változásaira.
    """

    keresett = prefix.strip().lower()

    talalatok = [
        oszlop
        for oszlop in oszlopok
        if str(oszlop)
        .strip()
        .lower()
        .startswith(keresett)
    ]

    if len(talalatok) != 1:

        raise RuntimeError(
            "Pontosan egy oszlopot vártunk a következő "
            f"prefixszel: {prefix!r}. "
            f"Találatok: {talalatok}"
        )

    return talalatok[0]


def numerikus_oszlop(
    sorozat: pd.Series,
) -> pd.Series:
    """
    OSMER mérési oszlopot numerikus pandas sorozattá alakít.

    A hiányzó mérési jelöléseket NaN értékké alakítjuk.
    """

    tisztitott = sorozat.replace(
        {
            "-": pd.NA,
            "—": pd.NA,
            "": pd.NA,
        }
    )

    return pd.to_numeric(
        tisztitott,
        errors="coerce",
    )


# ============================================================================
# 6. KIVÁLASZTOTT ÁLLOMÁSOK METAADATAINAK BETÖLTÉSE
# ============================================================================


def allomas_metaadatok_betoltese() -> pd.DataFrame:
    """
    Betölti a coverage scan során létrehozott OSMER állomáskatalógust,
    majd kiválasztja belőle az ENE, PIA és FSP állomásokat.

    A script szándékosan nem tartalmaz kézzel beírt koordinátákat vagy
    magasságokat.

    Így a metaadatok ugyanabból a hivatalos archív forrásból származnak,
    amelyet a coverage scan is használt.
    """

    if not JELOLT_KATALOGUS.exists():

        raise FileNotFoundError(
            "Nem található az FVG coverage candidate fájl:\n"
            f"{JELOLT_KATALOGUS}\n\n"
            "Előbb futtasd a scan_fvg_candidate_coverage.py scriptet."
        )

    katalogus = pd.read_csv(
        JELOLT_KATALOGUS
    )

    szukseges_oszlopok = {
        "station_code",
        "station_name",
        "network_type",
        "latitude",
        "longitude",
        "elevation_m",
        "archive_start_year",
        "archive_value",
        "elevation_band",
        "nearest_era5_grid_id",
        "nearest_era5_distance_km",
    }

    hianyzo_oszlopok = (
        szukseges_oszlopok
        - set(katalogus.columns)
    )

    if hianyzo_oszlopok:

        raise RuntimeError(
            "A jelöltkatalógusból hiányoznak szükséges oszlopok: "
            f"{sorted(hianyzo_oszlopok)}"
        )

    kivalasztott = katalogus[
        katalogus["station_code"].isin(
            KIVALASZTOTT_ALLOMASOK
        )
    ].copy()

    megtalalt_kodok = set(
        kivalasztott["station_code"]
    )

    vart_kodok = set(
        KIVALASZTOTT_ALLOMASOK
    )

    hianyzo_kodok = (
        vart_kodok
        - megtalalt_kodok
    )

    if hianyzo_kodok:

        raise RuntimeError(
            "Nem található minden kiválasztott állomás "
            "a jelöltkatalógusban. Hiányzik: "
            f"{sorted(hianyzo_kodok)}"
        )

    # Egy állomáskódhoz pontosan egy archív állomásverziót várunk.
    duplikalt = kivalasztott[
        "station_code"
    ].duplicated(
        keep=False
    )

    if duplikalt.any():

        problema = kivalasztott.loc[
            duplikalt,
            [
                "station_code",
                "station_name",
                "archive_value",
            ],
        ]

        raise RuntimeError(
            "A kiválasztott állomáskódok között nem egyedi "
            "archív bejegyzés található:\n"
            f"{problema.to_string(index=False)}"
        )

    kivalasztott["validation_role"] = (
        kivalasztott[
            "station_code"
        ].map(
            KIVALASZTOTT_ALLOMASOK
        )
    )

    return kivalasztott


# ============================================================================
# 7. CACHE-ELT OSMER HTML BETÖLTÉSE
# ============================================================================


def cache_html_betoltese(
    allomas_kod: str,
    ev: int,
) -> str:
    """
    Betölti egy állomás egy évének korábban cache-elt OSMER válaszát.

    A cache JSON-fájlja valójában egy JSON stringet tartalmaz,
    amelynek értéke maga a HTML.
    """

    fajl = cache_fajl_utvonala(
        allomas_kod,
        ev,
    )

    if not fajl.exists():

        raise FileNotFoundError(
            "Hiányzik egy szükséges OSMER cache-fájl:\n"
            f"{fajl}\n\n"
            "A script szándékosan nem tölt le új adatot. "
            "A hiányzó cache-t előbb a coverage scannerrel kell létrehozni."
        )

    with fajl.open(
        "r",
        encoding="utf-8",
    ) as kezelo:

        html_szoveg = json.load(
            kezelo
        )

    if not isinstance(
        html_szoveg,
        str,
    ):

        raise RuntimeError(
            "A cache nem a várt JSON-string formátumú:\n"
            f"{fajl}"
        )

    if "<table" not in html_szoveg.lower():

        raise RuntimeError(
            "A cache nem tartalmaz OSMER HTML-táblát:\n"
            f"{fajl}"
        )

    return html_szoveg


# ============================================================================
# 8. EGY OSMER ÉVES TÁBLA FELDOLGOZÁSA
# ============================================================================


def eves_tabla_feldolgozasa(
    html_szoveg: str,
    ev: int,
) -> pd.DataFrame:
    """
    Egy OSMER éves napi HTML-táblát egységes DataFrame-mé alakít.

    Megtartott meteorológiai változók:

    - napi csapadékösszeg;
    - napi minimum-hőmérséklet;
    - napi középhőmérséklet;
    - napi maximum-hőmérséklet.

    A teljes naptári évre újraindexelünk, ezért az OSMER által esetleg
    teljesen kihagyott napok is explicit NaN sorokként jelennek meg.
    """

    tablak = pd.read_html(
        StringIO(
            html_szoveg
        )
    )

    if not tablak:

        raise RuntimeError(
            f"Nem található HTML-tábla a(z) {ev}. évi válaszban."
        )

    nyers = tablak[0].copy()

    honap_oszlop = oszlop_keresese(
        nyers.columns,
        "mese",
    )

    nap_oszlop = oszlop_keresese(
        nyers.columns,
        "giorno",
    )

    csapadek_oszlop = oszlop_keresese(
        nyers.columns,
        "pioggia",
    )

    minimum_homerseklet_oszlop = (
        oszlop_keresese(
            nyers.columns,
            "temp. min",
        )
    )

    kozephomerseklet_oszlop = (
        oszlop_keresese(
            nyers.columns,
            "temp. med",
        )
    )

    maximum_homerseklet_oszlop = (
        oszlop_keresese(
            nyers.columns,
            "temp. max",
        )
    )

    normalizalt = pd.DataFrame(
        {
            "year": ev,
            "month": pd.to_numeric(
                nyers[
                    honap_oszlop
                ],
                errors="coerce",
            ),
            "day": pd.to_numeric(
                nyers[
                    nap_oszlop
                ],
                errors="coerce",
            ),
            "precip_mm": numerikus_oszlop(
                nyers[
                    csapadek_oszlop
                ]
            ),
            "temp_min_c": numerikus_oszlop(
                nyers[
                    minimum_homerseklet_oszlop
                ]
            ),
            "temp_mean_c": numerikus_oszlop(
                nyers[
                    kozephomerseklet_oszlop
                ]
            ),
            "temp_max_c": numerikus_oszlop(
                nyers[
                    maximum_homerseklet_oszlop
                ]
            ),
        }
    )

    normalizalt["date"] = pd.to_datetime(
        {
            "year": normalizalt[
                "year"
            ],
            "month": normalizalt[
                "month"
            ],
            "day": normalizalt[
                "day"
            ],
        },
        errors="coerce",
    )

    ervenytelen_datumok = int(
        normalizalt[
            "date"
        ].isna().sum()
    )

    if ervenytelen_datumok:

        raise RuntimeError(
            f"{ev}: {ervenytelen_datumok} "
            "érvénytelen dátum található az OSMER táblában."
        )

    duplikalt_datumok = normalizalt[
        "date"
    ].duplicated(
        keep=False
    )

    if duplikalt_datumok.any():

        problema = normalizalt.loc[
            duplikalt_datumok,
            [
                "date",
                "precip_mm",
                "temp_mean_c",
            ],
        ]

        raise RuntimeError(
            f"{ev}: duplikált napi sorok találhatók:\n"
            f"{problema.to_string(index=False)}"
        )

    teljes_ev = pd.date_range(
        start=f"{ev}-01-01",
        end=f"{ev}-12-31",
        freq="D",
    )

    normalizalt = (
        normalizalt
        .set_index(
            "date"
        )
        .reindex(
            teljes_ev
        )
    )

    normalizalt.index.name = "date"

    normalizalt["year"] = ev
    normalizalt["month"] = normalizalt.index.month
    normalizalt["day"] = normalizalt.index.day

    normalizalt = (
        normalizalt
        .reset_index()
    )

    return normalizalt


# ============================================================================
# 9. EGY KIVÁLASZTOTT ÁLLOMÁS TELJES 2010–2025 IDŐSORA
# ============================================================================


def allomas_idosor_osszeallitasa(
    metaadat: pd.Series,
) -> pd.DataFrame:
    """
    Összeállítja egy kiválasztott állomás teljes napi idősorát
    a helyi éves cache-fájlokból.
    """

    allomas_kod = str(
        metaadat["station_code"]
    )

    allomas_nev = str(
        metaadat["station_name"]
    )

    szerep = str(
        metaadat["validation_role"]
    )

    print()
    print(
        f"Állomás feldolgozása: "
        f"{allomas_nev} ({allomas_kod}) "
        f"[{szerep}]"
    )

    eves_adatkeretek = []

    for ev in range(
        KEZDO_EV,
        ZARO_EV + 1,
    ):

        html_szoveg = (
            cache_html_betoltese(
                allomas_kod,
                ev,
            )
        )

        eves_adatok = (
            eves_tabla_feldolgozasa(
                html_szoveg,
                ev,
            )
        )

        eves_adatkeretek.append(
            eves_adatok
        )

        homerseklet_db = int(
            eves_adatok[
                "temp_mean_c"
            ].notna().sum()
        )

        csapadek_db = int(
            eves_adatok[
                "precip_mm"
            ].notna().sum()
        )

        kozos_db = int(
            (
                eves_adatok[
                    "temp_mean_c"
                ].notna()
                & eves_adatok[
                    "precip_mm"
                ].notna()
            ).sum()
        )

        print(
            f"  {ev}: "
            f"T={homerseklet_db:3d}, "
            f"P={csapadek_db:3d}, "
            f"közös={kozos_db:3d}"
        )

    allomas_adatok = pd.concat(
        eves_adatkeretek,
        ignore_index=True,
    )

    # ----------------------------------------------------------------------
    # Állomás-metaadatok hozzáadása minden napi sorhoz.
    # ----------------------------------------------------------------------

    allomas_adatok.insert(
        0,
        "station_code",
        allomas_kod,
    )

    allomas_adatok.insert(
        1,
        "station_name",
        allomas_nev,
    )

    allomas_adatok.insert(
        2,
        "validation_role",
        szerep,
    )

    allomas_adatok.insert(
        3,
        "latitude",
        float(
            metaadat["latitude"]
        ),
    )

    allomas_adatok.insert(
        4,
        "longitude",
        float(
            metaadat["longitude"]
        ),
    )

    allomas_adatok.insert(
        5,
        "elevation_m",
        float(
            metaadat["elevation_m"]
        ),
    )

    allomas_adatok.insert(
        6,
        "elevation_band",
        str(
            metaadat["elevation_band"]
        ),
    )

    allomas_adatok.insert(
        7,
        "nearest_era5_grid_id",
        str(
            metaadat[
                "nearest_era5_grid_id"
            ]
        ),
    )

    allomas_adatok.insert(
        8,
        "nearest_era5_distance_km",
        float(
            metaadat[
                "nearest_era5_distance_km"
            ]
        ),
    )

    return allomas_adatok


# ============================================================================
# 10. KIMENET VALIDÁLÁSA
# ============================================================================


def kimenet_ellenorzese(
    adatok: pd.DataFrame,
) -> None:
    """
    Szigorú konzisztencia-ellenőrzést végez a végleges napi állományon.
    """

    print()
    print("=" * 100)
    print("KIMENET KONZISZTENCIA-ELLENŐRZÉSE")
    print("=" * 100)

    vart_datumok = pd.date_range(
        KEZDO_DATUM,
        ZARO_DATUM,
        freq="D",
    )

    vart_napok_allomasonkent = len(
        vart_datumok
    )

    vart_ossz_sor = (
        vart_napok_allomasonkent
        * len(
            KIVALASZTOTT_ALLOMASOK
        )
    )

    print(
        "Várt napok állomásonként: "
        f"{vart_napok_allomasonkent}"
    )

    print(
        "Várt összes sor: "
        f"{vart_ossz_sor}"
    )

    print(
        "Tényleges összes sor: "
        f"{len(adatok)}"
    )

    if len(adatok) != vart_ossz_sor:

        raise RuntimeError(
            "A teljes napi állomány sorszáma nem egyezik "
            "a várt értékkel."
        )

    duplikalt = adatok.duplicated(
        subset=[
            "station_code",
            "date",
        ],
        keep=False,
    )

    duplikalt_db = int(
        duplikalt.sum()
    )

    print(
        "Duplikált station-date sorok: "
        f"{duplikalt_db}"
    )

    if duplikalt_db:

        raise RuntimeError(
            "Duplikált station-date rekord található "
            "a végleges FVG napi állományban."
        )

    for allomas_kod in (
        KIVALASZTOTT_ALLOMASOK
    ):

        allomas_adatok = adatok[
            adatok[
                "station_code"
            ]
            == allomas_kod
        ]

        if (
            len(allomas_adatok)
            != vart_napok_allomasonkent
        ):

            raise RuntimeError(
                f"{allomas_kod}: hibás sorszám: "
                f"{len(allomas_adatok)}"
            )

        datumok = pd.DatetimeIndex(
            allomas_adatok[
                "date"
            ]
        )

        if not datumok.equals(
            vart_datumok
        ):

            raise RuntimeError(
                f"{allomas_kod}: a dátumsor nem egyezik "
                "a teljes 2010–2025 naptárral."
            )

    print(
        "Konzisztencia-ellenőrzés: RENDBEN"
    )


# ============================================================================
# 11. LEFEDETTSÉGI ÖSSZEFOGLALÓ KÉSZÍTÉSE
# ============================================================================


def osszefoglalo_keszitese(
    adatok: pd.DataFrame,
) -> pd.DataFrame:
    """
    Állomásonként összesíti a végleges export lefedettségét.
    """

    rekordok = []

    for (
        allomas_kod,
        allomas_adatok,
    ) in adatok.groupby(
        "station_code",
        sort=False,
    ):

        vart_napok = len(
            allomas_adatok
        )

        hom_min_ervenyes = int(
            allomas_adatok[
                "temp_min_c"
            ].notna().sum()
        )

        hom_atlag_ervenyes = int(
            allomas_adatok[
                "temp_mean_c"
            ].notna().sum()
        )

        hom_max_ervenyes = int(
            allomas_adatok[
                "temp_max_c"
            ].notna().sum()
        )

        csapadek_ervenyes = int(
            allomas_adatok[
                "precip_mm"
            ].notna().sum()
        )

        kozos_ervenyes = int(
            (
                allomas_adatok[
                    "temp_mean_c"
                ].notna()
                & allomas_adatok[
                    "precip_mm"
                ].notna()
            ).sum()
        )

        elso = allomas_adatok.iloc[
            0
        ]

        rekordok.append(
            {
                "station_code": allomas_kod,
                "station_name": elso[
                    "station_name"
                ],
                "validation_role": elso[
                    "validation_role"
                ],
                "latitude": elso[
                    "latitude"
                ],
                "longitude": elso[
                    "longitude"
                ],
                "elevation_m": elso[
                    "elevation_m"
                ],
                "nearest_era5_grid_id": elso[
                    "nearest_era5_grid_id"
                ],
                "nearest_era5_distance_km": elso[
                    "nearest_era5_distance_km"
                ],
                "expected_days": vart_napok,
                "temp_min_valid_days": (
                    hom_min_ervenyes
                ),
                "temp_mean_valid_days": (
                    hom_atlag_ervenyes
                ),
                "temp_max_valid_days": (
                    hom_max_ervenyes
                ),
                "precip_valid_days": (
                    csapadek_ervenyes
                ),
                "joint_valid_days": (
                    kozos_ervenyes
                ),
                "temp_mean_coverage_pct": (
                    hom_atlag_ervenyes
                    / vart_napok
                    * 100.0
                ),
                "precip_coverage_pct": (
                    csapadek_ervenyes
                    / vart_napok
                    * 100.0
                ),
                "joint_coverage_pct": (
                    kozos_ervenyes
                    / vart_napok
                    * 100.0
                ),
                "first_date": (
                    allomas_adatok[
                        "date"
                    ].min()
                ),
                "last_date": (
                    allomas_adatok[
                        "date"
                    ].max()
                ),
            }
        )

    return pd.DataFrame(
        rekordok
    )


# ============================================================================
# 12. FŐPROGRAM
# ============================================================================


def main() -> None:
    """
    Elkészíti a kiválasztott FVG állomások végleges napi exportját.
    """

    print(
        "FVG kiválasztott állomások napi exportjának indítása..."
    )

    print(
        f"Időszak: {KEZDO_DATUM} -> {ZARO_DATUM}"
    )

    print(
        "Állomások: "
        + ", ".join(
            KIVALASZTOTT_ALLOMASOK
        )
    )

    FVG_FELDOLGOZOTT_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    metaadatok = (
        allomas_metaadatok_betoltese()
    )

    teljes_adatkeretek = []

    # A dictionary sorrendjét megtartjuk:
    # ENE -> PIA -> FSP.
    for allomas_kod in (
        KIVALASZTOTT_ALLOMASOK
    ):

        meta_sor = metaadatok[
            metaadatok[
                "station_code"
            ]
            == allomas_kod
        ].iloc[0]

        allomas_adatok = (
            allomas_idosor_osszeallitasa(
                meta_sor
            )
        )

        teljes_adatkeretek.append(
            allomas_adatok
        )

    teljes_adat = pd.concat(
        teljes_adatkeretek,
        ignore_index=True,
    )

    teljes_adat = (
        teljes_adat
        .sort_values(
            [
                "station_code",
                "date",
            ]
        )
        .reset_index(
            drop=True
        )
    )

    kimenet_ellenorzese(
        teljes_adat
    )

    osszefoglalo = (
        osszefoglalo_keszitese(
            teljes_adat
        )
    )

    # ----------------------------------------------------------------------
    # CSV mentés.
    # ----------------------------------------------------------------------

    teljes_adat.to_csv(
        KIMENET_CSV,
        index=False,
        date_format="%Y-%m-%d",
    )

    # ----------------------------------------------------------------------
    # Parquet mentés.
    #
    # A Parquet lesz később a validációs script számára a célszerűbb
    # bemenet, mert gyorsabb és megtartja a numerikus/dátum adattípusokat.
    # ----------------------------------------------------------------------

    teljes_adat.to_parquet(
        KIMENET_PARQUET,
        index=False,
    )

    osszefoglalo.to_csv(
        OSSZEFOGLALO_CSV,
        index=False,
        date_format="%Y-%m-%d",
    )

    print()
    print("=" * 100)
    print("FVG KIVÁLASZTOTT ÁLLOMÁSOK ÖSSZEFOGLALÓJA")
    print("=" * 100)

    megjelenitendo = [
        "station_code",
        "station_name",
        "validation_role",
        "elevation_m",
        "expected_days",
        "temp_mean_valid_days",
        "precip_valid_days",
        "joint_valid_days",
        "temp_mean_coverage_pct",
        "precip_coverage_pct",
        "joint_coverage_pct",
    ]

    print(
        osszefoglalo[
            megjelenitendo
        ].to_string(
            index=False
        )
    )

    print()
    print(
        "Napi CSV mentve:"
    )
    print(
        KIMENET_CSV
    )

    print()
    print(
        "Napi Parquet mentve:"
    )
    print(
        KIMENET_PARQUET
    )

    print()
    print(
        "Összefoglaló CSV mentve:"
    )
    print(
        OSSZEFOGLALO_CSV
    )


if __name__ == "__main__":
    main()