"""
GeoSphere Austria napi klíma API feltérképezése
================================================

Cél
---
A GeoSphere Austria hivatalos, napi felbontású, minőségellenőrzött
állomásadatokat tartalmazó API-jának feltérképezése.

Dataset:

    klima-v2-1d

API:

    https://dataset.api.hub.geosphere.at/v1/station/historical/klima-v2-1d

Ebben a lépésben még NEM töltünk le hosszú meteorológiai idősorokat.

Csak:

    1. általános dataset-metaadatot;
    2. station metadata-t;
    3. parameter metadata-t

kérünk le.

Miért külön lépés?
------------------
Mielőtt 2010–2025 közötti adatokat töltenénk le, pontosan tudnunk kell:

    - milyen station ID-k vannak;
    - hogyan szerepel a station neve;
    - milyen koordinátaoszlopok vannak;
    - hogyan szerepel a magasság;
    - van-e start/end dátum;
    - milyen paraméterkód tartozik:
        * napi középhőmérséklethez;
        * Tmin-hez;
        * Tmax-hoz;
        * napi csapadékhoz;
    - hogyan vannak reprezentálva a quality flag-ek.

A nyers válaszokat is elmentjük, hogy reprodukálható legyen
az API-struktúra későbbi feldolgozása.

Kimeneti könyvtár
-----------------
data/raw/stations/austria/geosphere_metadata/

Fájlok
------
dataset_metadata.json
stations_metadata_raw.txt
parameters_metadata_raw.txt

Ha a station vagy parameter metadata CSV-ként értelmezhető:

stations_metadata.csv
parameters_metadata.csv
"""

from __future__ import annotations


# ============================================================================
# 1. IMPORTOK
# ============================================================================

import json
from io import StringIO
from pathlib import Path
from typing import Any

import pandas as pd
import requests


# ============================================================================
# 2. API KONFIGURÁCIÓ
# ============================================================================

API_ALAP = (
    "https://dataset.api.hub.geosphere.at/"
    "v1/station/historical/klima-v2-1d"
)

DATASET_METAADAT_URL = (
    f"{API_ALAP}/metadata"
)

ALLOMAS_METAADAT_URL = (
    f"{API_ALAP}/metadata/stations"
)

PARAMETER_METAADAT_URL = (
    f"{API_ALAP}/metadata/parameters"
)


# ============================================================================
# 3. PROJEKTÚTVONALAK
# ============================================================================

PROJEKT_GYOKER = Path(
    __file__
).resolve().parents[1]

KIMENET_KONYVTAR = (
    PROJEKT_GYOKER
    / "data"
    / "raw"
    / "stations"
    / "austria"
    / "geosphere_metadata"
)

DATASET_JSON_FAJL = (
    KIMENET_KONYVTAR
    / "dataset_metadata.json"
)

ALLOMAS_NYERS_FAJL = (
    KIMENET_KONYVTAR
    / "stations_metadata_raw.txt"
)

PARAMETER_NYERS_FAJL = (
    KIMENET_KONYVTAR
    / "parameters_metadata_raw.txt"
)

ALLOMAS_CSV_FAJL = (
    KIMENET_KONYVTAR
    / "stations_metadata.csv"
)

PARAMETER_CSV_FAJL = (
    KIMENET_KONYVTAR
    / "parameters_metadata.csv"
)


# ============================================================================
# 4. HTTP KONFIGURÁCIÓ
# ============================================================================

KERES_TIMEOUT_MASODPERC = 60

FEJLECEK = {
    "User-Agent": (
        "dolomites-weather-thesis-2026/"
        "geosphere-metadata-inspector"
    ),
    "Accept": "*/*",
}


# ============================================================================
# 5. HTTP SEGÉDFÜGGVÉNY
# ============================================================================


def lekeres(
    url: str,
) -> requests.Response:
    """
    HTTP GET kérés végrehajtása alapvető diagnosztikai kiírással.
    """

    print()
    print("-" * 100)

    print(
        f"Lekérés: {url}"
    )

    valasz = requests.get(
        url,
        headers=FEJLECEK,
        timeout=KERES_TIMEOUT_MASODPERC,
    )

    print(
        f"HTTP státusz: {valasz.status_code}"
    )

    print(
        "Content-Type: "
        f"{valasz.headers.get('Content-Type', 'ismeretlen')}"
    )

    print(
        "Válasz mérete: "
        f"{len(valasz.content):,} byte"
    )

    valasz.raise_for_status()

    return valasz


# ============================================================================
# 6. JSON STRUKTÚRA DIAGNOSZTIKA
# ============================================================================


def json_struktura_kiirasa(
    objektum: Any,
    nev: str = "root",
    melyseg: int = 0,
    max_melyseg: int = 3,
) -> None:
    """
    Röviden megmutatja egy JSON objektum szerkezetét.

    Nem írja ki az egész választ, csak a főbb kulcsokat és típusokat.
    """

    behuzas = "  " * melyseg

    if melyseg > max_melyseg:
        return

    if isinstance(
        objektum,
        dict,
    ):

        print(
            f"{behuzas}{nev}: dict "
            f"({len(objektum)} kulcs)"
        )

        for kulcs, ertek in list(
            objektum.items()
        )[:30]:

            json_struktura_kiirasa(
                objektum=ertek,
                nev=str(kulcs),
                melyseg=melyseg + 1,
                max_melyseg=max_melyseg,
            )

    elif isinstance(
        objektum,
        list,
    ):

        print(
            f"{behuzas}{nev}: list "
            f"({len(objektum)} elem)"
        )

        if objektum:

            json_struktura_kiirasa(
                objektum=objektum[0],
                nev="[0]",
                melyseg=melyseg + 1,
                max_melyseg=max_melyseg,
            )

    else:

        tipus = type(
            objektum
        ).__name__

        ertek_szoveg = repr(
            objektum
        )

        if len(
            ertek_szoveg
        ) > 120:

            ertek_szoveg = (
                ertek_szoveg[:117]
                + "..."
            )

        print(
            f"{behuzas}{nev}: "
            f"{tipus} = {ertek_szoveg}"
        )


# ============================================================================
# 7. CSV AUTOMATIKUS FELISMERÉS
# ============================================================================


def csv_parse_kiserlet(
    szoveg: str,
    nev: str,
) -> pd.DataFrame | None:
    """
    Megpróbál egy szöveges API-választ CSV táblaként feldolgozni.

    A GeoSphere metadata endpoint formátuma miatt nem feltételezzük
    előre, hogy vessző vagy pontosvessző a szeparátor.

    A pandas automatikus delimiter-felismerését használjuk.
    """

    try:

        tabla = pd.read_csv(
            StringIO(
                szoveg
            ),
            sep=None,
            engine="python",
        )

    except Exception as hiba:

        print(
            f"{nev}: nem sikerült CSV-ként feldolgozni."
        )

        print(
            f"Hiba: {hiba}"
        )

        return None

    if tabla.empty:

        print(
            f"{nev}: a CSV tábla üres."
        )

        return tabla

    print()
    print(
        f"{nev}: sikeresen feldolgozva CSV-ként."
    )

    print(
        f"Shape: {tabla.shape}"
    )

    print()

    print(
        "Oszlopok:"
    )

    for oszlop in tabla.columns:

        print(
            f"  {oszlop}: "
            f"{tabla[oszlop].dtype}"
        )

    return tabla


# ============================================================================
# 8. JSON TÁBLÁZAT FELISMERÉSI KÍSÉRLET
# ============================================================================


def json_tabla_kiserlet(
    objektum: Any,
) -> pd.DataFrame | None:
    """
    Egyszerű JSON struktúrából megpróbál DataFrame-et készíteni.

    Ez csak diagnosztikai fallback.

    Nem akarunk még ismeretlen nested struktúrára komplex
    feldolgozási logikát építeni.
    """

    if isinstance(
        objektum,
        list,
    ):

        if (
            objektum
            and isinstance(
                objektum[0],
                dict,
            )
        ):

            return pd.json_normalize(
                objektum
            )

    if isinstance(
        objektum,
        dict,
    ):

        # Gyakori API-struktúrák megvizsgálása.
        lehetseges_kulcsok = [
            "stations",
            "parameters",
            "data",
            "results",
            "features",
        ]

        for kulcs in (
            lehetseges_kulcsok
        ):

            ertek = objektum.get(
                kulcs
            )

            if (
                isinstance(
                    ertek,
                    list,
                )
                and ertek
                and isinstance(
                    ertek[0],
                    dict,
                )
            ):

                return pd.json_normalize(
                    ertek
                )

    return None


# ============================================================================
# 9. METAADAT-VÁLASZ FELDOLGOZÁSA
# ============================================================================


def tabla_metaadat_feldolgozasa(
    valasz: requests.Response,
    nev: str,
    nyers_fajl: Path,
    csv_fajl: Path,
) -> pd.DataFrame | None:
    """
    Station vagy parameter metadata feldolgozása.

    Mindig elmentjük a nyers választ.

    Ezután:

        1. megpróbáljuk JSON-ként;
        2. ha nem JSON, CSV-ként.

    Ha táblázatot sikerül készíteni, azt külön CSV-be mentjük.
    """

    szoveg = valasz.text

    nyers_fajl.write_text(
        szoveg,
        encoding="utf-8",
    )

    print()
    print(
        f"{nev} nyers válasz mentve:"
    )

    print(
        nyers_fajl
    )

    content_type = (
        valasz.headers
        .get(
            "Content-Type",
            "",
        )
        .lower()
    )

    tabla: pd.DataFrame | None = None

    # ----------------------------------------------------------------------
    # Először JSON.
    # ----------------------------------------------------------------------

    if (
        "json"
        in content_type
        or szoveg.lstrip().startswith(
            (
                "{",
                "[",
            )
        )
    ):

        try:

            objektum = valasz.json()

            print()
            print(
                f"{nev} JSON struktúra:"
            )

            json_struktura_kiirasa(
                objektum
            )

            tabla = json_tabla_kiserlet(
                objektum
            )

        except Exception as hiba:

            print(
                f"{nev}: JSON parsing hiba: {hiba}"
            )

    # ----------------------------------------------------------------------
    # Ha nem kaptunk táblát JSON-ból, próbáljuk CSV-ként.
    # ----------------------------------------------------------------------

    if tabla is None:

        tabla = csv_parse_kiserlet(
            szoveg=szoveg,
            nev=nev,
        )

    if tabla is None:

        print()
        print(
            f"{nev}: automatikusan nem alakítható "
            "egyszerű táblázattá."
        )

        print()
        print(
            "A válasz első 30 sora:"
        )

        print(
            "\n".join(
                szoveg.splitlines()[
                    :30
                ]
            )
        )

        return None

    tabla.to_csv(
        csv_fajl,
        index=False,
    )

    print()
    print(
        f"{nev} normalizált CSV mentve:"
    )

    print(
        csv_fajl
    )

    print()

    print(
        f"{nev} első 10 sora:"
    )

    print(
        tabla.head(
            10
        ).to_string(
            index=False
        )
    )

    return tabla


# ============================================================================
# 10. STATION METAADATA DIAGNOSZTIKA
# ============================================================================


def allomas_tabla_diagnosztika(
    tabla: pd.DataFrame,
) -> None:
    """
    A station metadata fontos mezőinek gyors áttekintése.

    Még nem feltételezzük az oszlopneveket.
    Csak olyan neveket keresünk, amelyek valószínűleg
    koordinátát, magasságot vagy időbeli lefedettséget jelentenek.
    """

    print()
    print("=" * 100)
    print("STATION METADATA — LEHETSÉGES FONTOS OSZLOPOK")
    print("=" * 100)

    keresesi_szavak = [
        "station",
        "name",
        "lat",
        "lon",
        "height",
        "elev",
        "alt",
        "start",
        "end",
        "from",
        "to",
        "state",
        "province",
        "parameter",
    ]

    talalatok = []

    for oszlop in tabla.columns:

        kisbetus = str(
            oszlop
        ).lower()

        if any(
            szo in kisbetus
            for szo in keresesi_szavak
        ):

            talalatok.append(
                oszlop
            )

    if not talalatok:

        print(
            "Automatikusan nem azonosítottunk "
            "egyértelmű metaadat-oszlopokat."
        )

        return

    for oszlop in talalatok:

        print(
            f"  {oszlop}"
        )

    print()

    print(
        "Mintasorok ezekkel az oszlopokkal:"
    )

    print(
        tabla[
            talalatok
        ]
        .head(
            15
        )
        .to_string(
            index=False
        )
    )


# ============================================================================
# 11. PARAMÉTER-METAADAT DIAGNOSZTIKA
# ============================================================================


def parameter_tabla_diagnosztika(
    tabla: pd.DataFrame,
) -> None:
    """
    A meteorológiai parameter metadata áttekintése.

    A következő körben ebből fogjuk meghatározni a szükséges
    hőmérséklet- és csapadék-paraméterkódokat.
    """

    print()
    print("=" * 100)
    print("PARAMETER METADATA")
    print("=" * 100)

    print(
        f"Paramétersorok: {len(tabla)}"
    )

    print()

    print(
        "Minden oszlop:"
    )

    for oszlop in tabla.columns:

        print(
            f"  {oszlop}"
        )

    print()

    print(
        "Első 25 sor:"
    )

    print(
        tabla.head(
            25
        ).to_string(
            index=False
        )
    )


# ============================================================================
# 12. FŐPROGRAM
# ============================================================================


def main() -> None:
    """
    Lefuttatja a GeoSphere Austria napi API metadata-inspekcióját.
    """

    print("=" * 100)

    print(
        "GEOSPHERE AUSTRIA — KLIMA-V2-1D API INSPEKCIÓ"
    )

    print("=" * 100)

    print()

    print(
        f"API endpoint:\n{API_ALAP}"
    )

    KIMENET_KONYVTAR.mkdir(
        parents=True,
        exist_ok=True,
    )

    # ======================================================================
    # A) ÁLTALÁNOS DATASET METAADAT
    # ======================================================================

    print()
    print("=" * 100)
    print("1. DATASET METAADAT")
    print("=" * 100)

    dataset_valasz = lekeres(
        DATASET_METAADAT_URL
    )

    try:

        dataset_json = (
            dataset_valasz.json()
        )

    except Exception as hiba:

        raise RuntimeError(
            "A dataset /metadata endpoint nem adott "
            "érvényes JSON választ."
        ) from hiba

    DATASET_JSON_FAJL.write_text(
        json.dumps(
            dataset_json,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print()
    print(
        "Dataset metadata JSON struktúra:"
    )

    json_struktura_kiirasa(
        dataset_json
    )

    print()
    print(
        "Dataset metadata mentve:"
    )

    print(
        DATASET_JSON_FAJL
    )

    # ======================================================================
    # B) STATION METAADAT
    # ======================================================================

    print()
    print("=" * 100)
    print("2. STATION METAADAT")
    print("=" * 100)

    allomas_valasz = lekeres(
        ALLOMAS_METAADAT_URL
    )

    allomas_tabla = (
        tabla_metaadat_feldolgozasa(
            valasz=allomas_valasz,
            nev="Station metadata",
            nyers_fajl=ALLOMAS_NYERS_FAJL,
            csv_fajl=ALLOMAS_CSV_FAJL,
        )
    )

    if allomas_tabla is not None:

        allomas_tabla_diagnosztika(
            allomas_tabla
        )

    # ======================================================================
    # C) PARAMETER METAADAT
    # ======================================================================

    print()
    print("=" * 100)
    print("3. PARAMETER METAADAT")
    print("=" * 100)

    parameter_valasz = lekeres(
        PARAMETER_METAADAT_URL
    )

    parameter_tabla = (
        tabla_metaadat_feldolgozasa(
            valasz=parameter_valasz,
            nev="Parameter metadata",
            nyers_fajl=PARAMETER_NYERS_FAJL,
            csv_fajl=PARAMETER_CSV_FAJL,
        )
    )

    if parameter_tabla is not None:

        parameter_tabla_diagnosztika(
            parameter_tabla
        )

    # ======================================================================
    # D) ÖSSZEFOGLALÓ
    # ======================================================================

    print()
    print("=" * 100)
    print("GEOSPHERE METAADAT INSPEKCIÓ BEFEJEZVE ✅")
    print("=" * 100)

    if allomas_tabla is not None:

        print(
            "Station metadata sorok: "
            f"{len(allomas_tabla):,}"
        )

    if parameter_tabla is not None:

        print(
            "Parameter metadata sorok: "
            f"{len(parameter_tabla):,}"
        )

    print()
    print(
        "Következő lépés: a tényleges station/parameter "
        "oszlopstruktúra alapján kiválasztjuk a "
        "2010–2025 validációra alkalmas dél-ausztriai állomásokat."
    )


if __name__ == "__main__":
    main()