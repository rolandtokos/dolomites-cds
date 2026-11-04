
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ERA5 — HŐMÉRSÉKLETI VALIDÁCIÓ MÓDSZERTANI AUDITJA

Szakdolgozat:
A Dolomitok meteorológiai adatainak térbeli és időbeli elemzése.

A program feladata:
    1. A 12 referenciaállomás azonosítóinak betöltése.
    2. A Tmin/Tmax eredmények kiválasztása a négy régióból.
    3. Az ALL és hiányzó állomásazonosítójú összesítések kizárása.
    4. A mértékegységek és módszertani mezők ellenőrzése.
    5. CSV- és szöveges ellenőrzési jelentés készítése.

Fontos:
    Csak a 12 korábban azonosított referenciaállomást
    használjuk fel.

    A regionális összesítő rekordokat nem tekintjük
    önálló meteorológiai állomásoknak.

    Az eredeti adatállományokat nem módosítjuk.
"""

from pathlib import Path
import json
import re

import pandas as pd


# ============================================================
# 1. PROJEKTBEÁLLÍTÁSOK
# ============================================================

PROJEKT = Path(__file__).resolve().parent.parent

ALAP = (
    PROJEKT
    / "reports/geospatial/stations/validation_12"
)

ALLOMASOK_FAJL = (
    ALAP / "station_era5_spatial_metadata_12.csv"
)

KIMENET = (
    ALAP
    / "spatial_analysis/rmse_spatial_relationships/"
    "robustness_checks"
)


# ============================================================
# 2. REGIONÁLIS VALIDÁCIÓS FORRÁSOK
# ============================================================

FORRASOK = {
    "Trentino": (
        "data/processed/analytics/stations/meteotrentino/"
        "validation/era5_vs_meteotrentino_summary_2010_2025.csv"
    ),

    "Dél-Tirol": (
        "reports/validation/south_tyrol/"
        "south_tyrol_temperature_validation_summary_2010_2025.csv"
    ),

    "Friuli–Venezia Giulia": (
        "data/processed/stations/fvg/validation/"
        "fvg_era5_temperature_metrics_2010_2025.csv"
    ),

    "Ausztria (Kelet-Tirol)": (
        "data/processed/stations/austria/validation/"
        "austria_era5_temperature_metrics_2010_2025.csv"
    ),
}


# ============================================================
# 3. HŐMÉRSÉKLETI VÁLTOZÓK
# ============================================================

VALTOZOK = {
    "tmin": "Tmin",
    "min_temperature": "Tmin",

    "tmax": "Tmax",
    "max_temperature": "Tmax",
}

CELSIUS_JELEK = {
    "degc",
    "°c",
    "c",
    "celsius",
    "degrees_celsius",
}


# ============================================================
# 4. ÁLLOMÁSAZONOSÍTÓK EGYSÉGESÍTÉSE
# ============================================================

def azonosito_tisztitasa(ertek):
    """
    Az állomásazonosítókat egységesíti.

    Példák:
        55.0    -> 55
        130.0   -> 130
        T0032   -> T0032
        11400MS -> 11400MS

    A hiányzó azonosítók üres karakterláncot kapnak.
    """

    if pd.isna(ertek):
        return ""

    szoveg = str(ertek).strip()

    if szoveg.lower() in {
        "",
        "nan",
        "none",
        "<na>",
    }:
        return ""

    # Csak a teljes egészében numerikus azonosítókat
    # alakítjuk át, a vezető nullás szöveges kódokat nem.
    if re.fullmatch(r"\d+\.0+", szoveg):
        return szoveg.split(".")[0]

    return szoveg


# ============================================================
# 5. CSV-FÁJLOK BEOLVASÁSA
# ============================================================

def csv_olvasasa(fajl):
    """
    CSV-adatállomány biztonságos beolvasása.

    Az oszlopokat kezdetben szövegként kezeljük,
    hogy az állomásazonosítók ne változzanak meg.
    """

    if not fajl.is_file():
        raise FileNotFoundError(
            f"Hiányzó bemeneti fájl: {fajl}"
        )

    for kodolas in (
        "utf-8-sig",
        "cp1252",
        "latin-1",
    ):

        try:
            return pd.read_csv(
                fajl,
                dtype="string",
                encoding=kodolas,
            )

        except UnicodeError:
            continue

    raise ValueError(
        f"Nem sikerült beolvasni: {fajl}"
    )


# ============================================================
# 6. OSZLOPNEVEK FELISMERÉSE
# ============================================================

def mezo_keresese(adat, jeloltek):
    """
    A különböző regionális oszlopnevek
    közül megkeresi az első megfelelőt.
    """

    oszlopok = {
        str(c).strip().lower(): c
        for c in adat.columns
    }

    return next(
        (
            oszlopok[j]
            for j in jeloltek
            if j in oszlopok
        ),
        None,
    )


def szam_olvasasa(ertek):
    """
    Numerikus érték biztonságos átalakítása.

    A tizedesvesszős és hiányzó értékeket
    is kezeli.
    """

    if pd.isna(ertek):
        return None

    szam = pd.to_numeric(
        str(ertek).strip().replace(",", "."),
        errors="coerce",
    )

    return (
        None
        if pd.isna(szam)
        else float(szam)
    )


# ============================================================
# 7. MÓDSZERTANI METAADATOK MEGŐRZÉSE
# ============================================================

def forras_leiro_mezoi(sor, oszlopok):
    """
    Megőrzi a validációs forrásban található,
    módszertanilag fontos mezőket.

    Ide tartozhatnak:
        - vizsgált időszak,
        - mintaszám,
        - adatlefedettség,
        - változónév,
        - mérési egység,
        - időbeli illesztés,
        - adatkorrekció.
    """

    fontos = (
        "year",
        "date",
        "period",
        "start",
        "end",
        "sample",
        "count",
        "pairs",
        "method",
        "correction",
        "aggregation",
        "definition",
        "unit",
        "variable",
        "sensor",
        "time",
        "alignment",
        "coverage",
        "scope",
        "role",
        "expected_days",
        "grid",
    )

    meta = {}

    for oszlop in oszlopok:

        nev = str(oszlop).lower()

        if (
            nev == "n"
            or any(szo in nev for szo in fontos)
        ):

            meta[oszlop] = (
                None
                if pd.isna(sor[oszlop])
                else str(sor[oszlop])
            )

    return meta


# ============================================================
# 8. MÉRTÉKEGYSÉGEK ELLENŐRZÉSE
# ============================================================

def mertekegyseg_besorolasa(
    sor,
    egyseg_mezo,
    mae_mezo,
    rmse_mezo,
):
    """
    Megkülönbözteti:
        1. Az explicit Celsius-megjelölést.
        2. A °C-ra utaló metrikaoszlopokat.
        3. A külön nem dokumentált mértékegységet.

    A hiányzó mértékegységet nem tekintjük
    automatikusan bizonyított Celsius-foknak.
    """

    egyseg = (
        str(sor[egyseg_mezo]).strip()
        if (
            egyseg_mezo
            and pd.notna(sor[egyseg_mezo])
        )
        else ""
    )

    if egyseg:

        if egyseg.lower() in CELSIUS_JELEK:
            return (
                egyseg,
                "DOKUMENTÁLT CELSIUS",
            )

        return (
            egyseg,
            "ELTÉRŐ / ELLENŐRIZENDŐ MÉRTÉKEGYSÉG",
        )

    # Például:
    # mae_c és rmse_c -> Celsius-fokra utaló oszlopnevek.
    if (
        str(mae_mezo).lower().endswith("_c")
        and str(rmse_mezo).lower().endswith("_c")
    ):

        return (
            "",
            "CELSIUSRA UTALÓ METRIKAOSZLOP",
        )

    return (
        "",
        "NINCS KÜLÖN JELÖLVE",
    )


# ============================================================
# 9. A 12 REFERENCIAÁLLOMÁS BETÖLTÉSE
# ============================================================

def referenciaallomasok():
    """
    A korábban ellenőrzött térinformatikai
    metaadattáblából betölti a 12 állomást.

    Ellenőrzi, hogy:
        - pontosan 12 állomás szerepeljen,
        - négy régiónk legyen,
        - minden régióhoz három állomás tartozzon.
    """

    adat = csv_olvasasa(
        ALLOMASOK_FAJL
    )

    kotelezo = {
        "regio",
        "station_id",
    }

    if not kotelezo.issubset(adat.columns):

        raise ValueError(
            "Hiányzik a regio vagy station_id oszlop."
        )

    adat["station_id"] = (
        adat["station_id"]
        .map(azonosito_tisztitasa)
    )

    adat["regio"] = (
        adat["regio"]
        .astype("string")
        .str.strip()
    )

    if (
        len(adat) != 12
        or adat.duplicated(
            ["regio", "station_id"]
        ).any()
    ):

        raise ValueError(
            "A metaadattábla nem pontosan "
            "12 különböző állomást tartalmaz."
        )

    if set(adat["regio"]) != set(FORRASOK):

        raise ValueError(
            "A régiók nem egyeznek a "
            "négy elvárt régióval."
        )

    darabok = (
        adat.groupby("regio")
        .size()
    )

    if not darabok.eq(3).all():

        raise ValueError(
            "Régiónként pontosan "
            "három állomást várunk."
        )

    return {
        regio: set(
            adat.loc[
                adat["regio"] == regio,
                "station_id",
            ]
        )
        for regio in FORRASOK
    }


# ============================================================
# 10. REGIONÁLIS VALIDÁCIÓS REKORDOK SZŰRÉSE
# ============================================================

def regio_feldolgozasa(
    regio,
    utvonal,
    elvart_kodok,
):
    """
    Kizárólag a három kiválasztott állomás
    Tmin és Tmax metrikáit dolgozza fel.

    Az ALL és az azonosító nélküli regionális
    összesítéseket kihagyja.

    Az összesítő rekordok számát külön jelenti.
    """

    adat = csv_olvasasa(
        PROJEKT / utvonal
    )

    id_mezo = mezo_keresese(
        adat,
        [
            "station_id",
            "station_code",
            "station_name",
        ],
    )

    valtozo_mezo = mezo_keresese(
        adat,
        [
            "variable",
            "temperature_variable",
            "parameter",
        ],
    )

    egyseg_mezo = mezo_keresese(
        adat,
        [
            "unit",
            "units",
            "measurement_unit",
        ],
    )

    mae_mezo = mezo_keresese(
        adat,
        ["mae_c", "mae"],
    )

    rmse_mezo = mezo_keresese(
        adat,
        ["rmse_c", "rmse"],
    )

    n_mezo = mezo_keresese(
        adat,
        ["n", "n_pairs", "valid_days"],
    )

    if not all([
        id_mezo,
        valtozo_mezo,
        mae_mezo,
        rmse_mezo,
    ]):

        raise ValueError(
            f"{regio}: hiányzó azonosító, "
            "változó, MAE vagy RMSE oszlop."
        )

    rekordok = []
    kizarva = []

    homersekleti_rekordok = 0

    # --------------------------------------------------------
    # 10.1. A validációs rekordok feldolgozása
    # --------------------------------------------------------

    for _, sor in adat.iterrows():

        eredeti_valtozo = str(
            sor[valtozo_mezo]
        ).strip().lower()

        valtozo = VALTOZOK.get(
            eredeti_valtozo
        )

        # Csak a Tmin és Tmax szerepel ebben az auditban.
        if valtozo is None:
            continue

        homersekleti_rekordok += 1

        kod = azonosito_tisztitasa(
            sor[id_mezo]
        )

        # ----------------------------------------------------
        # 10.2. Nem referenciaállomási rekordok kizárása
        # ----------------------------------------------------

        if kod not in elvart_kodok:

            kizarva.append(
                kod or "<hiányzó azonosító>"
            )

            continue

        # ----------------------------------------------------
        # 10.3. MAE és RMSE ellenőrzése
        # ----------------------------------------------------

        mae = szam_olvasasa(
            sor[mae_mezo]
        )

        rmse = szam_olvasasa(
            sor[rmse_mezo]
        )

        if (
            mae is None
            or rmse is None
            or mae < 0
            or rmse < mae
        ):

            raise ValueError(
                f"{regio}/{kod}/{valtozo}: "
                "hibás vagy hiányzó MAE/RMSE."
            )

        # ----------------------------------------------------
        # 10.4. Mértékegység vizsgálata
        # ----------------------------------------------------

        egyseg, allapot = mertekegyseg_besorolasa(
            sor,
            egyseg_mezo,
            mae_mezo,
            rmse_mezo,
        )

        # ----------------------------------------------------
        # 10.5. Módszertani metaadatok megőrzése
        # ----------------------------------------------------

        meta = forras_leiro_mezoi(
            sor,
            adat.columns,
        )

        rekordok.append({
            "regio": regio,

            "station_id": kod,

            "valtozo": valtozo,

            "forras_valtozo": eredeti_valtozo,

            "mae": mae,

            "rmse": rmse,

            "mintaszam_forras": (
                szam_olvasasa(sor[n_mezo])
                if n_mezo
                else None
            ),

            "mertekegyseg": egyseg,

            "mertekegyseg_allapot": allapot,

            "forras": utvonal,

            "modszertani_metaadatok": json.dumps(
                meta,
                ensure_ascii=False,
            ),
        })

    # ========================================================
    # 11. A HÁROM ÁLLOMÁS ELLENŐRZÉSE
    # ========================================================

    eredmeny = pd.DataFrame(
        rekordok
    )

    if eredmeny.empty:

        raise ValueError(
            f"{regio}: nem található "
            "felhasználható Tmin/Tmax rekord."
        )

    # Pontosan három állomás két-két változóját várjuk.
    elvart_parok = {
        (kod, valtozo)
        for kod in elvart_kodok
        for valtozo in ("Tmin", "Tmax")
    }

    talalt_parok = list(
        zip(
            eredmeny["station_id"],
            eredmeny["valtozo"],
        )
    )

    if len(talalt_parok) != len(set(talalt_parok)):

        raise ValueError(
            f"{regio}: duplikált állomás–változó pár "
            "a kiválasztott állomások között!"
        )

    if set(talalt_parok) != elvart_parok:

        hianyzok = (
            elvart_parok - set(talalt_parok)
        )

        raise ValueError(
            f"{regio}: hiányzó metrikapárok: "
            f"{sorted(hianyzok)}"
        )

    # ========================================================
    # 12. REGIONÁLIS ÖSSZESÍTÉS
    # ========================================================

    print(f"\nRÉGIÓ: {regio}")

    print(
        f"  Eredeti rekordok: {len(adat)}"
    )

    print(
        "  Tmin/Tmax rekordok a forrásban: "
        f"{homersekleti_rekordok}"
    )

    print(
        "  Megtartott állomási rekordok: "
        f"{len(eredmeny)}"
    )

    print(
        "  Kizárt összesítő/egyéb rekordok: "
        f"{len(kizarva)}"
    )

    if kizarva:

        print(
            "  Kizárt azonosítók: "
            + ", ".join(kizarva)
        )

    print(
        "  Mértékegység-állapot: "
        + ", ".join(
            sorted(
                eredmeny[
                    "mertekegyseg_allapot"
                ].unique()
            )
        )
    )

    osszesites = {
        "regio": regio,

        "eredeti_rekordok": len(adat),

        "forras_tmin_tmax_rekordok": (
            homersekleti_rekordok
        ),

        "megtartott_allomasi_rekordok": (
            len(eredmeny)
        ),

        "kizart_osszefoglalo_rekordok": (
            len(kizarva)
        ),

        "kizart_azonositok": (
            " | ".join(kizarva)
        ),

        "forras": utvonal,
    }

    return eredmeny, osszesites


# ============================================================
# 13. FŐPROGRAM
# ============================================================

def main():

    print("=" * 87)
    print(
        "ERA5 — HŐMÉRSÉKLETI MÓDSZERTANI AUDIT "
        "(12 REFERENCIAÁLLOMÁS)"
    )
    print("=" * 87)

    # --------------------------------------------------------
    # 13.1. Az állomások és validációs adatok beolvasása
    # --------------------------------------------------------

    elvart = referenciaallomasok()

    tablazatok = []
    osszesitesek = []

    for regio, utvonal in FORRASOK.items():

        resz, ossz = regio_feldolgozasa(
            regio,
            utvonal,
            elvart[regio],
        )

        tablazatok.append(resz)
        osszesitesek.append(ossz)

    eredmeny = pd.concat(
        tablazatok,
        ignore_index=True,
    )

    # --------------------------------------------------------
    # 13.2. A 24 állomási metrikarekord ellenőrzése
    # --------------------------------------------------------

    if (
        len(eredmeny) != 24
        or eredmeny.duplicated([
            "regio",
            "station_id",
            "valtozo",
        ]).any()
    ):

        raise ValueError(
            "Nem 24 egyedi állomás–Tmin/Tmax "
            "rekord keletkezett."
        )

    # --------------------------------------------------------
    # 13.3. Kimeneti könyvtár és fájlok
    # --------------------------------------------------------

    KIMENET.mkdir(
        parents=True,
        exist_ok=True,
    )

    csv_cel = (
        KIMENET
        / "temperature_methodology_audit_12_stations.csv"
    )

    stat_cel = (
        KIMENET
        / "temperature_methodology_source_summary.csv"
    )

    txt_cel = (
        KIMENET
        / "temperature_methodology_audit_report.txt"
    )

    # --------------------------------------------------------
    # 13.4. Ellenőrző táblák mentése
    # --------------------------------------------------------

    eredmeny.to_csv(
        csv_cel,
        index=False,
        encoding="utf-8-sig",
    )

    pd.DataFrame(
        osszesitesek
    ).to_csv(
        stat_cel,
        index=False,
        encoding="utf-8-sig",
    )

    # --------------------------------------------------------
    # 13.5. Mértékegységek összesítése
    # --------------------------------------------------------

    statuszok = (
        eredmeny.groupby([
            "regio",
            "mertekegyseg_allapot",
        ])
        .size()
    )

    jelent = [
        "ERA5 — MÓDSZERTANI AUDIT",
        "=" * 75,

        f"Referenciaállomások: 12",

        f"Tmin/Tmax rekordok: {len(eredmeny)}",

        "",

        "MÉRTÉKEGYSÉGEK:",

        statuszok.to_string(),

        "",

        "MÓDSZERTANI MEGJEGYZÉSEK:",

        (
            "A _c végű metrikaoszlop Celsius-fokra "
            "utal, de nem külön unit mező."
        ),

        (
            "A többi hiányzó mértékegységet a "
            "feldolgozó scriptben kell igazolni."
        ),

        (
            "A fájlnevekben szereplő 2010–2025 időszak "
            "nem bizonyítja azonos tényleges lefedettséget."
        ),

        (
            "A napi aggregációk és magasságkorrekciók "
            "egyezése külön ellenőrizendő."
        ),

        "",

        "KIZÁRT ÖSSZESÍTŐ REKORDOK:",
    ]

    for sor in osszesitesek:

        jelent.append(
            f"{sor['regio']}: "
            f"{sor['kizart_osszefoglalo_rekordok']} sor — "
            f"{sor['kizart_azonositok'] or 'nincs'}"
        )

    txt_cel.write_text(
        "\n".join(jelent) + "\n",
        encoding="utf-8",
    )

    # ========================================================
    # 14. KONZOLOS EREDMÉNYEK
    # ========================================================

    print("\nMÉRTÉKEGYSÉG-AUDIT")

    print(
        statuszok.to_string()
    )

    print(
        "\nSikeres ellenőrzés: "
        "12 állomás × 2 változó = 24 rekord."
    )

    print("\nElkészült fájlok:")

    for cel in (
        csv_cel,
        stat_cel,
        txt_cel,
    ):

        print(f"  {cel}")

    print(
        "\nA regionális eredmények módszertani "
        "összehasonlíthatósága további "
        "forrásellenőrzést igényel."
    )


# ============================================================
# 15. PROGRAM INDÍTÁSA
# ============================================================

if __name__ == "__main__":
    main()
