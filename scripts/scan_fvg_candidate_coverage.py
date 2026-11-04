"""
ARPA FVG / OSMER meteorológiai állomások napi adatlefedettségének vizsgálata.

A script célja
--------------
A script az OSMER hivatalos történeti archívumából automatikusan:

1. kiolvassa a történeti archívumban elérhető állomásokat;
2. kiszűri a szakdolgozat vizsgálati területére eső állomásokat;
3. kizárja azokat a történeti állomásverziókat, amelyeket az OSMER
   kifejezetten megszűntként / lecseréltként jelöl;
4. lekéri a napi adatokat a közös validációs időszakra;
5. kiszámolja külön:
   - a napi középhőmérséklet lefedettségét,
   - a napi csapadék lefedettségét,
   - a két változó együttes lefedettségét;
6. az eredményeket CSV-fájlokba menti.

Elsődleges validációs időszak
-----------------------------
2010-01-01 -> 2025-12-31

Ez ugyanaz a közös időablak, amelyet a többi regionális
meteorológiai szolgáltató esetében is használunk.

Hivatalos adatforrás
--------------------
OSMER történeti archívum:

    https://www.osmer.fvg.it/archivio.php?ln=&p=dati

A napi adatok AJAX végpontja:

    https://www.osmer.fvg.it/ajax/getStationData.php

A szerver válasza:

    JSON string
        -> HTML
        -> napi HTML-tábla

Fontos módszertani megjegyzés
-----------------------------
Az OSMER archívuma külön állomásként kezeli az egyes történeti
állomásverziókat.

Például egy áthelyezett vagy lecserélt állomás megjelenhet:

    régi állomásazonosítóval
    +
    új állomásazonosítóval.

Ezért a script NEM fűzi automatikusan össze a különböző
állomásverziókat egyetlen idősorrá.

Az olyan archív bejegyzések, amelyek nevében szerepel például:

    "(fino al 18/02/2021)"

alapértelmezés szerint kimaradnak az automatikus lefedettségvizsgálatból.

A script kíméli a nyilvános OSMER szervert:

- minden sikeres éves lekérés helyi cache-be kerül;
- a már cache-elt év nem kerül újra letöltésre;
- a hálózati kérések között várakozás van;
- átmeneti hibák esetén újrapróbálkozik;
- a --csak-lista kapcsolóval adatletöltés nélkül ellenőrizhető
  a jelöltlista.

Kimeneti fájlok
---------------
Teljes archív állomáskatalógus:

    data/processed/stations/fvg/
        fvg_osmer_archive_station_catalog.csv

Lefedettségvizsgálatra kijelölt állomások:

    data/processed/stations/fvg/
        fvg_osmer_coverage_candidates.csv

Évenkénti lefedettség:

    data/processed/stations/fvg/
        fvg_candidate_coverage_yearly_2010_2025.csv

Teljes időszakra összesített lefedettség:

    data/processed/stations/fvg/
        fvg_candidate_coverage_2010_2025.csv

Nyers éves cache:

    data/raw/stations/fvg/osmer_daily_cache/
"""

from __future__ import annotations


# ============================================================================
# 1. IMPORTOK
# ============================================================================

import argparse
import calendar
import json
import math
import re
import time
from dataclasses import dataclass
from datetime import datetime
from io import StringIO
from pathlib import Path

import pandas as pd
import requests
from lxml import html as lxml_html


# ============================================================================
# 2. PROJEKTÚTVONALAK
# ============================================================================

PROJEKT_GYOKER = Path(__file__).resolve().parents[1]

NYERS_ADAT_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "raw"
    / "stations"
    / "fvg"
)

CACHE_KONYVTAR = (
    NYERS_ADAT_KONYVTAR
    / "osmer_daily_cache"
)

FELDOLGOZOTT_ADAT_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "processed"
    / "stations"
    / "fvg"
)

ARCHIV_KATALOGUS_CSV = (
    FELDOLGOZOTT_ADAT_KONYVTAR
    / "fvg_osmer_archive_station_catalog.csv"
)

JELOLT_KATALOGUS_CSV = (
    FELDOLGOZOTT_ADAT_KONYVTAR
    / "fvg_osmer_coverage_candidates.csv"
)


# ============================================================================
# 3. OSMER VÉGPONTOK
# ============================================================================

ARCHIV_OLDAL_URL = (
    "https://www.osmer.fvg.it/archivio.php?ln=&p=dati"
)

NAPI_ADAT_URL = (
    "https://www.osmer.fvg.it/ajax/getStationData.php"
)

OSMER_ALAP_URL = "https://www.osmer.fvg.it"


# ============================================================================
# 4. VALIDÁCIÓS IDŐSZAK
# ============================================================================

ALAPERTELMEZETT_KEZDO_EV = 2010
ALAPERTELMEZETT_ZARO_EV = 2025


# ============================================================================
# 5. A SZAKDOLGOZAT VIZSGÁLATI TERÜLETE
# ============================================================================
#
# Ugyanazt a külső, fél ERA5-gridcellával kibővített tartományt használjuk,
# mint a projekt többi állomásválasztási lépésében.
#
# A tényleges 0,25° ERA5 gridpontok közepei:
#
#   szélesség:  45.75 ... 46.75
#   hosszúság:  10.75 ... 13.00
#
# A külső vizsgálati keret ezért ennél fél cellával nagyobb.

VIZSGALATI_LAT_MIN = 45.625
VIZSGALATI_LAT_MAX = 46.875

VIZSGALATI_LON_MIN = 10.625
VIZSGALATI_LON_MAX = 13.125


# ============================================================================
# 6. ERA5 GRID DEFINÍCIÓ
# ============================================================================

ERA5_SZELESSEGEK = [
    round(45.75 + 0.25 * index, 2)
    for index in range(5)
]

ERA5_HOSSZUSAGOK = [
    round(10.75 + 0.25 * index, 2)
    for index in range(10)
]

ERA5_GRIDPONTOK = [
    (szelesseg, hosszusag)
    for szelesseg in ERA5_SZELESSEGEK
    for hosszusag in ERA5_HOSSZUSAGOK
]


# ============================================================================
# 7. HÁLÓZATI BEÁLLÍTÁSOK
# ============================================================================

KERES_TIMEOUT_MASODPERC = 60

# Szándékosan használunk várakozást az éves lekérések között,
# hogy ne terheljük indokolatlanul a nyilvános OSMER szervert.
KERES_KOZTI_VARAKOZAS_MASODPERC = 0.50

MAX_UJRAPROBALKOZAS = 3

BONGESZO_AZONOSITO = (
    "Mozilla/5.0 "
    "(X11; Linux x86_64) "
    "AppleWebKit/537.36 "
    "(KHTML, like Gecko) "
    "Chrome/154.0.0.0 Safari/537.36"
)


# ============================================================================
# 8. ADATMODELL
# ============================================================================


@dataclass(frozen=True)
class ArchivAllomas:
    """
    Egy OSMER archívumban szereplő meteorológiai állomás.

    Az `archiv_ertek` mezőt változtatás nélkül megőrizzük, mert az AJAX
    végpont nem pusztán az állomáskódot várja, hanem a HTML <option>
    teljes `value` értékét.

    Példa:

        FSP@Forni di Sopra@syn@46.409798@12.593680@922
    """

    allomas_kod: str
    allomas_nev: str
    halozat_tipus: str
    szelesseg: float
    hosszusag: float
    magassag_m: float
    archiv_kezdo_ev: int
    archiv_ertek: str


# ============================================================================
# 9. ÁLTALÁNOS SEGÉDFÜGGVÉNYEK
# ============================================================================


def biztonsagos_fajlnev(ertek: str) -> str:
    """
    Fájlrendszerben biztonságosan használható nevet készít.

    Az állomáskódok jellemzően eleve egyszerűek, de ezzel elkerüljük,
    hogy egy különleges karakter problémát okozzon a cache-ben.
    """

    tisztitott = re.sub(
        r"[^A-Za-z0-9_.-]+",
        "_",
        ertek,
    )

    return tisztitott.strip("_") or "allomas"


def magassagi_kategoria(
    magassag_m: float,
) -> str:
    """
    Az állomást a projektben használt magassági kategóriába sorolja.

    Kategóriák
    ----------
    low:
        750 méter alatt

    mid:
        750 és 1499 méter között

    high:
        1500 métertől
    """

    if magassag_m < 750:
        return "low"

    if magassag_m < 1500:
        return "mid"

    return "high"


def haversine_tavolsag_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """
    Két WGS84 koordináta közötti gömbi távolság kilométerben.
    """

    fold_sugar_km = 6371.0088

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)

    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1)
        * math.cos(phi2)
        * math.sin(delta_lambda / 2.0) ** 2
    )

    c = 2.0 * math.atan2(
        math.sqrt(a),
        math.sqrt(1.0 - a),
    )

    return fold_sugar_km * c


def legkozelebbi_era5_gridpont(
    szelesseg: float,
    hosszusag: float,
) -> dict:
    """
    Megkeresi az állomáshoz legközelebb eső ERA5 gridpontot.
    """

    legjobb_lat = None
    legjobb_lon = None
    legjobb_tavolsag = float("inf")

    for grid_lat, grid_lon in ERA5_GRIDPONTOK:

        tavolsag = haversine_tavolsag_km(
            szelesseg,
            hosszusag,
            grid_lat,
            grid_lon,
        )

        if tavolsag < legjobb_tavolsag:

            legjobb_lat = grid_lat
            legjobb_lon = grid_lon
            legjobb_tavolsag = tavolsag

    return {
        "nearest_era5_lat": legjobb_lat,
        "nearest_era5_lon": legjobb_lon,
        "nearest_era5_grid_id": (
            f"{legjobb_lat:.2f}_{legjobb_lon:.2f}"
        ),
        "nearest_era5_distance_km": legjobb_tavolsag,
    }


# ============================================================================
# 10. OSMER SESSION LÉTREHOZÁSA
# ============================================================================


def osmer_session_letrehozasa() -> tuple[requests.Session, str]:
    """
    Böngészőszerű HTTP sessiont hoz létre.

    Elsőként megnyitjuk az OSMER archívum főoldalát. Ez létrehozza
    a PHP sessiont.

    A böngésző működő AJAX kérésében azt láttuk, hogy az oldal használja
    a következő cookie-t is:

        meteofvg_cookie=1

    Ezt a sessionben reprodukáljuk.

    Visszatérési érték
    ------------------
    tuple
        (HTTP session, archív oldal HTML tartalma)
    """

    session = requests.Session()

    session.headers.update(
        {
            "User-Agent": BONGESZO_AZONOSITO,
            "Accept-Language": "en-US,en;q=0.9",
        }
    )

    valasz = session.get(
        ARCHIV_OLDAL_URL,
        timeout=KERES_TIMEOUT_MASODPERC,
    )

    valasz.raise_for_status()

    session.cookies.set(
        "meteofvg_cookie",
        "1",
        domain="www.osmer.fvg.it",
        path="/",
    )

    return session, valasz.text


# ============================================================================
# 11. OSMER ARCHÍV ÁLLOMÁSLISTA FELDOLGOZÁSA
# ============================================================================


def archiv_allomaskatalogus_feldolgozasa(
    archiv_html: str,
) -> pd.DataFrame:
    """
    Kiolvassa az OSMER archív oldal állomáslistáját.

    Egy állomás HTML-értéke például:

        FSP@Forni di Sopra@syn@46.409798@12.593680@922

    Emellett az <option> elem tartalmazza:

        data-start="2004"

    mezőt is.

    Az archívum saját állomáslistáját használjuk, mert ez explicit módon
    külön kezeli a történeti állomásverziókat.
    """

    dokumentum = lxml_html.fromstring(
        archiv_html
    )

    opciok = dokumentum.xpath(
        '//select[@id="stazione"]/option[@value]'
    )

    rekordok: list[dict] = []

    for opcio in opciok:

        archiv_ertek = (
            opcio.get("value") or ""
        ).strip()

        if not archiv_ertek:
            continue

        reszek = archiv_ertek.split("@")

        if len(reszek) != 6:

            print(
                "FIGYELMEZTETÉS: váratlan állomásformátum: "
                f"{archiv_ertek}"
            )

            continue

        (
            allomas_kod,
            allomas_nev,
            halozat_tipus,
            szelesseg_szoveg,
            hosszusag_szoveg,
            magassag_szoveg,
        ) = reszek

        kezdo_ev_szoveg = opcio.get(
            "data-start"
        )

        try:

            szelesseg = float(
                szelesseg_szoveg
            )

            hosszusag = float(
                hosszusag_szoveg
            )

            magassag_m = float(
                magassag_szoveg
            )

            archiv_kezdo_ev = int(
                kezdo_ev_szoveg
            )

        except (
            TypeError,
            ValueError,
        ):

            print(
                "FIGYELMEZTETÉS: hibás állomás-metaadat: "
                f"{archiv_ertek}"
            )

            continue

        rekordok.append(
            {
                "station_code": allomas_kod,
                "station_name": allomas_nev,
                "network_type": halozat_tipus,
                "latitude": szelesseg,
                "longitude": hosszusag,
                "elevation_m": magassag_m,
                "archive_start_year": archiv_kezdo_ev,
                "archive_value": archiv_ertek,
            }
        )

    adatkeret = pd.DataFrame(
        rekordok
    )

    if adatkeret.empty:

        raise RuntimeError(
            "Nem sikerült egyetlen OSMER archív "
            "állomást sem feldolgozni."
        )

    return adatkeret


# ============================================================================
# 12. ARCHÍV KATALÓGUS KIEGÉSZÍTÉSE
# ============================================================================


def archiv_katalogus_kiegeszitese(
    adatkeret: pd.DataFrame,
) -> pd.DataFrame:
    """
    Hozzáadja:

    - a vizsgálati területen belül/kívül jelzőt;
    - a magassági kategóriát;
    - a megszűnt állomásverzió jelzőt;
    - a legközelebbi ERA5 gridpontot.
    """

    eredmeny = adatkeret.copy()

    eredmeny["inside_study_domain"] = (
        eredmeny["latitude"].between(
            VIZSGALATI_LAT_MIN,
            VIZSGALATI_LAT_MAX,
            inclusive="both",
        )
        & eredmeny["longitude"].between(
            VIZSGALATI_LON_MIN,
            VIZSGALATI_LON_MAX,
            inclusive="both",
        )
    )

    eredmeny["elevation_band"] = (
        eredmeny["elevation_m"].apply(
            magassagi_kategoria
        )
    )

    # Az OSMER egyértelműen megjelöli a korábbi,
    # lecserélt állomásverziókat például így:
    #
    #   Barcis (fino al 18/02/2021)
    #
    # Ezeket nem akarjuk automatikusan egy újabb állomással
    # homogén 2010-2025 idősorrá összefűzni.
    eredmeny["is_discontinued_version"] = (
        eredmeny["station_name"]
        .str.contains(
            r"\(fino al ",
            case=False,
            regex=True,
            na=False,
        )
    )

    grid_rekordok = []

    for _, sor in eredmeny.iterrows():

        grid_rekordok.append(
            legkozelebbi_era5_gridpont(
                float(sor["latitude"]),
                float(sor["longitude"]),
            )
        )

    grid_adatkeret = pd.DataFrame(
        grid_rekordok,
        index=eredmeny.index,
    )

    eredmeny = pd.concat(
        [
            eredmeny,
            grid_adatkeret,
        ],
        axis=1,
    )

    return eredmeny


# ============================================================================
# 13. LEFEDETTSÉGVIZSGÁLATI JELÖLTEK KIVÁLASZTÁSA
# ============================================================================


def jelolt_allomasok_kivalasztasa(
    katalogus: pd.DataFrame,
    kezdo_ev: int,
) -> pd.DataFrame:
    """
    Kiválasztja azokat az állomásokat, amelyeket érdemes lefedettségre
    részletesen megvizsgálni.

    Automatikus feltételek
    ----------------------
    1. Az állomás a szakdolgozat vizsgálati területén belül legyen.

    2. Az archív állomás kezdőéve ne legyen későbbi a validáció
       kezdőévénél.

    3. Ne legyen kifejezetten régi / megszűnt állomásverzióként jelölve.

    Fontos:
    -------
    Ez még NEM a végleges validációs állomásválasztás.

    A végleges döntést később a tényleges 2010-2025 T/P lefedettség,
    magasság, földrajzi reprezentativitás és ERA5-gridtávolság alapján
    hozzuk meg.
    """

    jeloltek = katalogus[
        katalogus["inside_study_domain"]
        & (
            katalogus["archive_start_year"]
            <= kezdo_ev
        )
        & ~katalogus[
            "is_discontinued_version"
        ]
    ].copy()

    jeloltek = jeloltek.sort_values(
        [
            "elevation_band",
            "elevation_m",
            "station_name",
        ]
    ).reset_index(
        drop=True
    )

    return jeloltek


# ============================================================================
# 14. HELYI CACHE KEZELÉSE
# ============================================================================


def cache_fajl_utvonala(
    allomas_kod: str,
    ev: int,
) -> Path:
    """
    Egy állomás egy évéhez tartozó cache-fájl útvonala.
    """

    allomas_konyvtar = (
        CACHE_KONYVTAR
        / biztonsagos_fajlnev(
            allomas_kod
        )
    )

    return (
        allomas_konyvtar
        / (
            f"{biztonsagos_fajlnev(allomas_kod)}"
            f"_{ev}.json"
        )
    )


def cache_html_beolvasasa(
    fajl: Path,
) -> str | None:
    """
    Beolvassa egy korábban sikeresen letöltött éves válasz cache-ét.

    Ha a fájl nem létezik, None értékkel tér vissza.
    """

    if not fajl.exists():
        return None

    with fajl.open(
        "r",
        encoding="utf-8",
    ) as kezelo:

        ertek = json.load(
            kezelo
        )

    if not isinstance(
        ertek,
        str,
    ):

        raise RuntimeError(
            "A cache tartalma nem a várt szöveges "
            f"formátumú: {fajl}"
        )

    return ertek


def cache_html_mentese(
    fajl: Path,
    html_szoveg: str,
) -> None:
    """
    Elment egy sikeres OSMER éves HTML-választ a helyi cache-be.
    """

    fajl.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with fajl.open(
        "w",
        encoding="utf-8",
    ) as kezelo:

        json.dump(
            html_szoveg,
            kezelo,
            ensure_ascii=False,
        )


# ============================================================================
# 15. EGY ÁLLOMÁS EGY ÉVÉNEK LETÖLTÉSE
# ============================================================================


def allomas_ev_html_lekerese(
    session: requests.Session,
    allomas: ArchivAllomas,
    ev: int,
) -> tuple[str, bool]:
    """
    Lekéri egy állomás teljes éves napi adatsorát.

    Visszatérési érték
    ------------------
    tuple
        (HTML szöveg, frissen_letoltve)

    Ha a második érték False, akkor az eredmény helyi cache-ből származik.
    """

    cache_fajl = cache_fajl_utvonala(
        allomas.allomas_kod,
        ev,
    )

    cache_tartalom = cache_html_beolvasasa(
        cache_fajl
    )

    if cache_tartalom is not None:

        return (
            cache_tartalom,
            False,
        )

    adat = {
        # Év.
        "a": str(ev),

        # Az OSMER 99 értékkel jelöli a "minden hónap" opciót.
        "m": "99",

        # Napi módban a böngésző letiltja a nap mezőt,
        # a JavaScript azonban továbbra is elküldi annak aktuális értékét.
        #
        # A teljes éves H_3 + m=99 lekérésnél maga a napérték nem
        # befolyásolja a visszakapott teljes éves táblát.
        "g": str(datetime.now().day),

        # Nem csak a station code kell, hanem a teljes HTML option érték.
        "s": allomas.archiv_ertek,

        # H_3 = giornalieri = napi adatok.
        "t": "H_3",

        "ln": "",
        "o": "visualizza",
    }

    fejlecek = {
        "Accept": (
            "application/json, "
            "text/javascript, */*; q=0.01"
        ),
        "Content-Type": (
            "application/x-www-form-urlencoded; "
            "charset=UTF-8"
        ),
        "X-Requested-With": (
            "XMLHttpRequest"
        ),
        "Origin": OSMER_ALAP_URL,
        "Referer": ARCHIV_OLDAL_URL,
    }

    utolso_hiba: Exception | None = None

    for probalkozas in range(
        1,
        MAX_UJRAPROBALKOZAS + 1,
    ):

        try:

            valasz = session.post(
                NAPI_ADAT_URL,
                data=adat,
                headers=fejlecek,
                timeout=KERES_TIMEOUT_MASODPERC,
            )

            if valasz.status_code == 400:

                raise RuntimeError(
                    "Az OSMER HTTP 400 Bad Request "
                    "választ adott."
                )

            valasz.raise_for_status()

            dekodolt_valasz = (
                valasz.json()
            )

            if not isinstance(
                dekodolt_valasz,
                str,
            ):

                raise RuntimeError(
                    "Az OSMER JSON-válasza nem szöveg."
                )

            if (
                "<table"
                not in dekodolt_valasz.lower()
            ):

                raise RuntimeError(
                    "Az OSMER válaszában nem található "
                    "HTML-tábla."
                )

            cache_html_mentese(
                cache_fajl,
                dekodolt_valasz,
            )

            time.sleep(
                KERES_KOZTI_VARAKOZAS_MASODPERC
            )

            return (
                dekodolt_valasz,
                True,
            )

        except (
            requests.RequestException,
            ValueError,
            RuntimeError,
        ) as hiba:

            utolso_hiba = hiba

            if (
                probalkozas
                >= MAX_UJRAPROBALKOZAS
            ):
                break

            print(
                "      újrapróbálkozás "
                f"{probalkozas}/"
                f"{MAX_UJRAPROBALKOZAS - 1}: "
                f"{hiba}"
            )

            # Egy esetleg lejárt PHP session miatt újra megnyitjuk
            # az archív főoldalt.
            frissites = session.get(
                ARCHIV_OLDAL_URL,
                timeout=KERES_TIMEOUT_MASODPERC,
            )

            frissites.raise_for_status()

            session.cookies.set(
                "meteofvg_cookie",
                "1",
                domain="www.osmer.fvg.it",
                path="/",
            )

            time.sleep(
                KERES_KOZTI_VARAKOZAS_MASODPERC
            )

    raise RuntimeError(
        f"Nem sikerült lekérni: "
        f"{allomas.allomas_nev}, {ev}. "
        f"Utolsó hiba: {utolso_hiba}"
    )


# ============================================================================
# 16. NAPI TÁBLA OSZLOPAINAK AZONOSÍTÁSA
# ============================================================================


def oszlop_keresese(
    oszlopok,
    prefix: str,
) -> str:
    """
    Megkeres egy HTML-táblaoszlopot kis/nagybetűtől független prefix alapján.
    """

    keresett_prefix = (
        prefix.lower()
    )

    talalatok = [
        oszlop
        for oszlop in oszlopok
        if str(oszlop)
        .strip()
        .lower()
        .startswith(
            keresett_prefix
        )
    ]

    if len(talalatok) != 1:

        raise RuntimeError(
            "Pontosan egy olyan oszlopot vártunk, "
            f"amely ezzel kezdődik: {prefix!r}. "
            f"Találatok: {talalatok}"
        )

    return talalatok[0]


# ============================================================================
# 17. NAPI HTML-TÁBLA FELDOLGOZÁSA
# ============================================================================


def napi_tabla_feldolgozasa(
    html_szoveg: str,
    ev: int,
) -> tuple[pd.DataFrame, dict]:
    """
    Az OSMER HTML-tábláját normalizált napi DataFrame-mé alakítja.

    Hiányzó értékek
    ----------------
    Az OSMER a hiányzó méréseket "-" karakterrel jelöli.

    Ezt valódi NaN értékké alakítjuk.

    Különösen fontos:

        "-" csapadék != 0 mm csapadék

    A kettő tudományosan teljesen más jelentésű.
    """

    tablak = pd.read_html(
        StringIO(
            html_szoveg
        )
    )

    if not tablak:

        raise RuntimeError(
            "Az OSMER válaszában nem található "
            "feldolgozható HTML-tábla."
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

    kozephomerseklet_oszlop = (
        oszlop_keresese(
            nyers.columns,
            "temp. med",
        )
    )

    honap = pd.to_numeric(
        nyers[honap_oszlop],
        errors="coerce",
    )

    nap = pd.to_numeric(
        nyers[nap_oszlop],
        errors="coerce",
    )

    csapadek = pd.to_numeric(
        nyers[
            csapadek_oszlop
        ].replace(
            {
                "-": pd.NA,
                "—": pd.NA,
                "": pd.NA,
            }
        ),
        errors="coerce",
    )

    kozephomerseklet = pd.to_numeric(
        nyers[
            kozephomerseklet_oszlop
        ].replace(
            {
                "-": pd.NA,
                "—": pd.NA,
                "": pd.NA,
            }
        ),
        errors="coerce",
    )

    normalizalt = pd.DataFrame(
        {
            "year": ev,
            "month": honap,
            "day": nap,
            "precip_mm": csapadek,
            "temp_mean_c": (
                kozephomerseklet
            ),
        }
    )

    normalizalt["date"] = (
        pd.to_datetime(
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
    )

    ervenytelen_datum_sorok = int(
        normalizalt[
            "date"
        ].isna().sum()
    )

    normalizalt = normalizalt[
        normalizalt[
            "date"
        ].notna()
    ].copy()

    duplikalt_datum_sorok = int(
        normalizalt[
            "date"
        ]
        .duplicated(
            keep=False
        )
        .sum()
    )

    if duplikalt_datum_sorok:

        # Nem átlagolunk és nem összegezünk automatikusan
        # duplikált meteorológiai napokat.
        #
        # Az utolsó előfordulást tartjuk meg, a rendellenességet pedig
        # külön diagnosztikai mezőben megőrizzük.
        normalizalt = (
            normalizalt
            .drop_duplicates(
                subset=["date"],
                keep="last",
            )
        )

    normalizalt = (
        normalizalt
        .sort_values(
            "date"
        )
    )

    teljes_ev_index = pd.date_range(
        start=f"{ev}-01-01",
        end=f"{ev}-12-31",
        freq="D",
    )

    # A teljes évre újraindexelünk.
    #
    # Így akkor is explicit hiányzó nap keletkezik,
    # ha az OSMER HTML egy adott dátumot teljesen kihagyott.
    normalizalt = (
        normalizalt
        .set_index(
            "date"
        )
        .reindex(
            teljes_ev_index
        )
    )

    normalizalt.index.name = "date"

    normalizalt["year"] = ev

    normalizalt["month"] = (
        normalizalt.index.month
    )

    normalizalt["day"] = (
        normalizalt.index.day
    )

    diagnosztika = {
        "raw_rows_returned": len(
            nyers
        ),
        "invalid_date_rows": (
            ervenytelen_datum_sorok
        ),
        "duplicate_date_rows": (
            duplikalt_datum_sorok
        ),
        "expected_days": len(
            teljes_ev_index
        ),
    }

    return (
        normalizalt,
        diagnosztika,
    )


# ============================================================================
# 18. EGY ÉV LEFEDETTSÉGÉNEK KISZÁMÍTÁSA
# ============================================================================


def eves_lefedettseg_szamitasa(
    allomas: ArchivAllomas,
    ev: int,
    napi_adatok: pd.DataFrame,
    diagnosztika: dict,
) -> dict:
    """
    Kiszámolja egy állomás egy évének:

    - hőmérsékleti,
    - csapadék,
    - közös T+P

    napi lefedettségét.
    """

    homerseklet_ervenyes = (
        napi_adatok[
            "temp_mean_c"
        ].notna()
    )

    csapadek_ervenyes = (
        napi_adatok[
            "precip_mm"
        ].notna()
    )

    kozos_ervenyes = (
        homerseklet_ervenyes
        & csapadek_ervenyes
    )

    vart_napok = int(
        diagnosztika[
            "expected_days"
        ]
    )

    homerseklet_ervenyes_napok = int(
        homerseklet_ervenyes.sum()
    )

    csapadek_ervenyes_napok = int(
        csapadek_ervenyes.sum()
    )

    kozos_ervenyes_napok = int(
        kozos_ervenyes.sum()
    )

    return {
        "station_code": (
            allomas.allomas_kod
        ),
        "station_name": (
            allomas.allomas_nev
        ),
        "latitude": (
            allomas.szelesseg
        ),
        "longitude": (
            allomas.hosszusag
        ),
        "elevation_m": (
            allomas.magassag_m
        ),
        "archive_start_year": (
            allomas.archiv_kezdo_ev
        ),
        "year": ev,
        "expected_days": (
            vart_napok
        ),
        "raw_rows_returned": (
            diagnosztika[
                "raw_rows_returned"
            ]
        ),
        "invalid_date_rows": (
            diagnosztika[
                "invalid_date_rows"
            ]
        ),
        "duplicate_date_rows": (
            diagnosztika[
                "duplicate_date_rows"
            ]
        ),
        "temperature_valid_days": (
            homerseklet_ervenyes_napok
        ),
        "precipitation_valid_days": (
            csapadek_ervenyes_napok
        ),
        "joint_valid_days": (
            kozos_ervenyes_napok
        ),
        "temperature_coverage_pct": (
            homerseklet_ervenyes_napok
            / vart_napok
            * 100.0
        ),
        "precipitation_coverage_pct": (
            csapadek_ervenyes_napok
            / vart_napok
            * 100.0
        ),
        "joint_coverage_pct": (
            kozos_ervenyes_napok
            / vart_napok
            * 100.0
        ),
    }


# ============================================================================
# 19. TELJES IDŐSZAK LEFEDETTSÉGÉNEK ÖSSZESÍTÉSE
# ============================================================================


def teljes_lefedettseg_osszesitese(
    eves_adatok: pd.DataFrame,
    jeloltek: pd.DataFrame,
) -> pd.DataFrame:
    """
    Az évenkénti lefedettségi adatokat egyetlen sorra összesíti
    állomásonként.
    """

    osszesitett = (
        eves_adatok
        .groupby(
            [
                "station_code",
                "station_name",
            ],
            as_index=False,
        )
        .agg(
            expected_days=(
                "expected_days",
                "sum",
            ),
            temperature_valid_days=(
                "temperature_valid_days",
                "sum",
            ),
            precipitation_valid_days=(
                "precipitation_valid_days",
                "sum",
            ),
            joint_valid_days=(
                "joint_valid_days",
                "sum",
            ),
            years_scanned=(
                "year",
                "nunique",
            ),
            total_invalid_date_rows=(
                "invalid_date_rows",
                "sum",
            ),
            total_duplicate_date_rows=(
                "duplicate_date_rows",
                "sum",
            ),
        )
    )

    osszesitett[
        "temperature_coverage_pct"
    ] = (
        osszesitett[
            "temperature_valid_days"
        ]
        / osszesitett[
            "expected_days"
        ]
        * 100.0
    )

    osszesitett[
        "precipitation_coverage_pct"
    ] = (
        osszesitett[
            "precipitation_valid_days"
        ]
        / osszesitett[
            "expected_days"
        ]
        * 100.0
    )

    osszesitett[
        "joint_coverage_pct"
    ] = (
        osszesitett[
            "joint_valid_days"
        ]
        / osszesitett[
            "expected_days"
        ]
        * 100.0
    )

    meta_oszlopok = [
        "station_code",
        "station_name",
        "latitude",
        "longitude",
        "elevation_m",
        "elevation_band",
        "archive_start_year",
        "network_type",
        "nearest_era5_grid_id",
        "nearest_era5_distance_km",
    ]

    metaadat = (
        jeloltek[
            meta_oszlopok
        ]
        .drop_duplicates(
            subset=[
                "station_code",
                "station_name",
            ],
            keep="first",
        )
    )

    osszesitett = (
        osszesitett.merge(
            metaadat,
            on=[
                "station_code",
                "station_name",
            ],
            how="left",
            validate="1:1",
        )
    )

    osszesitett = (
        osszesitett
        .sort_values(
            [
                "joint_coverage_pct",
                "nearest_era5_distance_km",
            ],
            ascending=[
                False,
                True,
            ],
        )
        .reset_index(
            drop=True
        )
    )

    return osszesitett


# ============================================================================
# 20. JELÖLTLISTA KIÍRÁSA
# ============================================================================


def jelolt_osszefoglalo_kiirasa(
    katalogus: pd.DataFrame,
    jeloltek: pd.DataFrame,
    kezdo_ev: int,
) -> None:
    """
    Áttekinthetően kiírja a lefedettségvizsgálat előtt a jelölt állomásokat.
    """

    print()

    print("=" * 100)

    print(
        "FVG / OSMER LEFEDETTSÉGVIZSGÁLAT JELÖLTJEI"
    )

    print("=" * 100)

    print(
        "Archív állomások száma: "
        f"{len(katalogus)}"
    )

    print(
        "A szakdolgozat vizsgálati területén belül: "
        f"{int(katalogus['inside_study_domain'].sum())}"
    )

    print(
        f"{kezdo_ev}-ben vagy korábban indult: "
        f"{int((katalogus['archive_start_year'] <= kezdo_ev).sum())}"
    )

    print(
        "Megszűnt / lecserélt "
        "'(fino al ...)' állomásverziók: "
        f"{int(katalogus['is_discontinued_version'].sum())}"
    )

    print(
        "Lefedettségvizsgálatra kijelölt állomások: "
        f"{len(jeloltek)}"
    )

    print()

    print("Magassági kategóriák:")

    print(
        jeloltek[
            "elevation_band"
        ]
        .value_counts()
        .to_string()
    )

    print()

    print("JELÖLT ÁLLOMÁSOK")

    print("-" * 100)

    megjelenitendo_oszlopok = [
        "station_code",
        "station_name",
        "archive_start_year",
        "elevation_m",
        "elevation_band",
        "latitude",
        "longitude",
        "nearest_era5_grid_id",
        "nearest_era5_distance_km",
    ]

    print(
        jeloltek[
            megjelenitendo_oszlopok
        ]
        .to_string(
            index=False
        )
    )


# ============================================================================
# 21. TELJES LEFEDETTSÉGVIZSGÁLAT FUTTATÁSA
# ============================================================================


def lefedettsegvizsgalat_futtatasa(
    session: requests.Session,
    jeloltek: pd.DataFrame,
    kezdo_ev: int,
    zaro_ev: int,
) -> pd.DataFrame:
    """
    Lekéri és feldolgozza az összes jelölt állomás összes vizsgált évét.
    """

    rekordok: list[dict] = []

    osszes_allomas_ev = (
        len(jeloltek)
        * (
            zaro_ev
            - kezdo_ev
            + 1
        )
    )

    feldolgozott = 0

    for _, sor in jeloltek.iterrows():

        allomas = ArchivAllomas(
            allomas_kod=str(
                sor["station_code"]
            ),
            allomas_nev=str(
                sor["station_name"]
            ),
            halozat_tipus=str(
                sor["network_type"]
            ),
            szelesseg=float(
                sor["latitude"]
            ),
            hosszusag=float(
                sor["longitude"]
            ),
            magassag_m=float(
                sor["elevation_m"]
            ),
            archiv_kezdo_ev=int(
                sor["archive_start_year"]
            ),
            archiv_ertek=str(
                sor["archive_value"]
            ),
        )

        print()

        print(
            "Állomás: "
            f"{allomas.allomas_nev} "
            f"({allomas.allomas_kod})"
        )

        for ev in range(
            kezdo_ev,
            zaro_ev + 1,
        ):

            feldolgozott += 1

            try:

                (
                    html_szoveg,
                    frissen_letoltve,
                ) = allomas_ev_html_lekerese(
                    session,
                    allomas,
                    ev,
                )

                (
                    napi_adatok,
                    diagnosztika,
                ) = napi_tabla_feldolgozasa(
                    html_szoveg,
                    ev,
                )

                rekord = (
                    eves_lefedettseg_szamitasa(
                        allomas,
                        ev,
                        napi_adatok,
                        diagnosztika,
                    )
                )

                rekordok.append(
                    rekord
                )

                forras = (
                    "letöltés"
                    if frissen_letoltve
                    else "cache"
                )

                print(
                    f"  {ev}: "
                    f"T={rekord['temperature_coverage_pct']:6.2f}% "
                    f"P={rekord['precipitation_coverage_pct']:6.2f}% "
                    f"közös={rekord['joint_coverage_pct']:6.2f}% "
                    f"[{forras}] "
                    f"({feldolgozott}/{osszes_allomas_ev})"
                )

            except Exception as hiba:

                # A hibás station-year sem tűnik el csendben.
                #
                # Megőrizzük az outputban 0 lefedettséggel és az error
                # mezőben a konkrét hibával.
                vart_napok = (
                    366
                    if calendar.isleap(ev)
                    else 365
                )

                print(
                    f"  {ev}: HIBA - {hiba}"
                )

                rekordok.append(
                    {
                        "station_code": (
                            allomas.allomas_kod
                        ),
                        "station_name": (
                            allomas.allomas_nev
                        ),
                        "latitude": (
                            allomas.szelesseg
                        ),
                        "longitude": (
                            allomas.hosszusag
                        ),
                        "elevation_m": (
                            allomas.magassag_m
                        ),
                        "archive_start_year": (
                            allomas.archiv_kezdo_ev
                        ),
                        "year": ev,
                        "expected_days": (
                            vart_napok
                        ),
                        "raw_rows_returned": 0,
                        "invalid_date_rows": 0,
                        "duplicate_date_rows": 0,
                        "temperature_valid_days": 0,
                        "precipitation_valid_days": 0,
                        "joint_valid_days": 0,
                        "temperature_coverage_pct": 0.0,
                        "precipitation_coverage_pct": 0.0,
                        "joint_coverage_pct": 0.0,
                        "error": str(
                            hiba
                        ),
                    }
                )

    return pd.DataFrame(
        rekordok
    )


# ============================================================================
# 22. PARANCSSORI ARGUMENTUMOK
# ============================================================================


def argumentumok_feldolgozasa() -> argparse.Namespace:
    """
    Feldolgozza a parancssori kapcsolókat.
    """

    parser = argparse.ArgumentParser(
        description=(
            "ARPA FVG / OSMER meteorológiai állomások "
            "napi adatlefedettségének vizsgálata."
        )
    )

    parser.add_argument(
        "--kezdo-ev",
        type=int,
        default=ALAPERTELMEZETT_KEZDO_EV,
        help=(
            "A validációs időszak első éve. "
            f"Alapértelmezés: {ALAPERTELMEZETT_KEZDO_EV}."
        ),
    )

    parser.add_argument(
        "--zaro-ev",
        type=int,
        default=ALAPERTELMEZETT_ZARO_EV,
        help=(
            "A validációs időszak utolsó éve. "
            f"Alapértelmezés: {ALAPERTELMEZETT_ZARO_EV}."
        ),
    )

    parser.add_argument(
        "--csak-lista",
        action="store_true",
        help=(
            "Csak az archív állomáskatalógust és a jelöltlistát "
            "készíti el. Történeti napi adatot nem tölt le."
        ),
    )

    return parser.parse_args()


# ============================================================================
# 23. FŐPROGRAM
# ============================================================================


def main() -> None:
    """
    Az FVG / OSMER lefedettségvizsgálat teljes munkafolyamata.
    """

    argumentumok = (
        argumentumok_feldolgozasa()
    )

    if (
        argumentumok.kezdo_ev
        > argumentumok.zaro_ev
    ):

        raise ValueError(
            "A --kezdo-ev értéke nem lehet nagyobb "
            "a --zaro-ev értékénél."
        )

    NYERS_ADAT_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    CACHE_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    FELDOLGOZOTT_ADAT_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print(
        "Hivatalos OSMER történeti archívum megnyitása..."
    )

    (
        session,
        archiv_html,
    ) = osmer_session_letrehozasa()

    print(
        "OSMER archív állomáslista feldolgozása..."
    )

    katalogus = (
        archiv_allomaskatalogus_feldolgozasa(
            archiv_html
        )
    )

    katalogus = (
        archiv_katalogus_kiegeszitese(
            katalogus
        )
    )

    katalogus.to_csv(
        ARCHIV_KATALOGUS_CSV,
        index=False,
    )

    jeloltek = (
        jelolt_allomasok_kivalasztasa(
            katalogus,
            argumentumok.kezdo_ev,
        )
    )

    jeloltek.to_csv(
        JELOLT_KATALOGUS_CSV,
        index=False,
    )

    jelolt_osszefoglalo_kiirasa(
        katalogus,
        jeloltek,
        argumentumok.kezdo_ev,
    )

    print()

    print(
        "Archív állomáskatalógus mentve:"
    )

    print(
        ARCHIV_KATALOGUS_CSV
    )

    print()

    print(
        "Lefedettségvizsgálati jelöltlista mentve:"
    )

    print(
        JELOLT_KATALOGUS_CSV
    )

    if argumentumok.csak_lista:

        print()

        print(
            "--csak-lista mód: "
            "a történeti napi lefedettségvizsgálat "
            "nem indult el."
        )

        return

    print()

    print("=" * 100)

    print(
        "NAPI LEFEDETTSÉGVIZSGÁLAT INDÍTÁSA "
        f"{argumentumok.kezdo_ev}-"
        f"{argumentumok.zaro_ev}"
    )

    print("=" * 100)

    eves_adatok = (
        lefedettsegvizsgalat_futtatasa(
            session,
            jeloltek,
            argumentumok.kezdo_ev,
            argumentumok.zaro_ev,
        )
    )

    eves_kimenet = (
        FELDOLGOZOTT_ADAT_KONYVTAR
        / (
            "fvg_candidate_coverage_yearly_"
            f"{argumentumok.kezdo_ev}_"
            f"{argumentumok.zaro_ev}.csv"
        )
    )

    eves_adatok.to_csv(
        eves_kimenet,
        index=False,
    )

    osszesitett = (
        teljes_lefedettseg_osszesitese(
            eves_adatok,
            jeloltek,
        )
    )

    osszesitett_kimenet = (
        FELDOLGOZOTT_ADAT_KONYVTAR
        / (
            "fvg_candidate_coverage_"
            f"{argumentumok.kezdo_ev}_"
            f"{argumentumok.zaro_ev}.csv"
        )
    )

    osszesitett.to_csv(
        osszesitett_kimenet,
        index=False,
    )

    print()

    print("=" * 100)

    print(
        "VÉGSŐ LEFEDETTSÉGI ÖSSZEFOGLALÓ"
    )

    print("=" * 100)

    osszefoglalo_oszlopok = [
        "station_code",
        "station_name",
        "elevation_m",
        "elevation_band",
        "temperature_coverage_pct",
        "precipitation_coverage_pct",
        "joint_coverage_pct",
        "nearest_era5_grid_id",
        "nearest_era5_distance_km",
    ]

    print(
        osszesitett[
            osszefoglalo_oszlopok
        ]
        .to_string(
            index=False
        )
    )

    print()

    print(
        "Évenkénti lefedettség mentve:"
    )

    print(
        eves_kimenet
    )

    print()

    print(
        "Teljes időszak összesített lefedettsége mentve:"
    )

    print(
        osszesitett_kimenet
    )


if __name__ == "__main__":
    main()